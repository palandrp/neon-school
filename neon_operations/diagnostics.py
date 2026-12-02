"""Bounded, opt-in support capture; operational logs never contain HTTP bodies.

The recorder is process-local and bound to one authenticated browser session.
Only completed reports persist, in private SQLite tables included in protected database snapshots.
"""
import contextvars
import datetime as dt
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import resource
import shutil
import sys
import threading
import time
import traceback
from . import db

VERSION = '0.2.6'
MAX_SECONDS = 900
MAX_REQUESTS = 100
MAX_EVENTS = 300
MAX_CAPTURE_BYTES = 512 * 1024
MAX_REPORTS = 100
MAX_ACTIVE = 20
LOCK = threading.RLock()
ACTIVE = {}
CURRENT = contextvars.ContextVar('diagnostic_request', default=None)
LOG = logging.getLogger('neon_operations.diagnostics')
LOG.setLevel(logging.INFO)
LOG.propagate = False
LOG.addHandler(logging.NullHandler())
KNOWN_ROUTES = frozenset('/ /app.js /guide.js /diagnostics.js /style.css /healthz /api/session /api/login /api/logout /auth/google /auth/callback /api/state /api/help /api/import /api/import/preview /api/import/apply /api/users /api/audit /api/record /api/diagnostics/start /api/diagnostics/finish /api/diagnostics/cancel /api/diagnostics/reports /api/diagnostics/download /api/diagnostics/ack /api/diagnostics/delete /api/diagnostics/notifications'.split())
CAPTURE_ROUTES = frozenset('/api/state /api/help /api/import /api/import/preview /api/import/apply /api/users /api/audit /api/record'.split())
# Only typed business fields are captured. Free text, identities, file bytes and credentials are excluded.
FIELDS = frozenset('id table rev delete student_id group_id enrollment_id season_id start end date period_start period_end coverage_mode modules lessons amount price capacity active weekday time status void position'.split())
ENUM = {'table': frozenset('students groups enrollments payments pauses attendance exceptions seasons'.split()), 'coverage_mode': frozenset(('legacy','monthly','custom')), 'status': frozenset(('present','absent','excused','unknown'))}
ID = re.compile(r'^[0-9a-f]{32}$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
CLOCK = re.compile(r'^\d{2}:\d{2}$')
MODULES = frozenset(('neon_operations.db','neon_operations.pool','neon_operations.etl','neon_operations.import_ui','neon_operations.web','neon_operations.access'))
FUNCTIONS = frozenset('handle_request require payload send transaction connect save delete audit validate monthly_end schedule check_attendance check_payment_coverage snapshot import_folder baseline put read workbook prepare run verify issue backup backup_locked can_read matrix'.split())

# Fixed developer-authored error messages only; dynamic parser messages are not collected.
SAFE_ERRORS = frozenset((
    'A request identifier is required for new payments.',
    'A valid record revision is required.',
    'Account changed; refresh.',
    'Account email cannot be changed.',
    'Account not authorized.',
    'Another import is running. Try again after it finishes.',
    'At least one enabled admin is required.',
    'Attendance identity is immutable. Delete and create a corrected record.',
    'Attendance requires an eligible, non-cancelled, non-future lesson.',
    'Calendar change conflicts with recorded attendance. Resolve attendance records first.',
    'Calendar change leaves a payment without eligible lessons. Correct or void the payment before changing the calendar.',
    'Cannot change a payment into legacy mode.',
    'Choose 1–24 months.',
    'Coverage overlaps an existing payment. Choose another period or correct the existing payment.',
    'Coverage period contains no eligible lessons in this enrollment.',
    'Deletion not permitted; end enrollment, deactivate group or void payment instead.',
    'Duplicate JSON key.',
    'Empty object required.',
    'End precedes start.',
    'Enrollment links are immutable.',
    'Expired OAuth state.',
    'Google sign-in failed.',
    'Group belongs to another season.',
    'Group season is immutable.',
    'Imported credits must be positive.',
    'Insufficient permissions.',
    'Invalid CSRF token.',
    'Invalid JSON.',
    'Invalid OAuth state.',
    'Invalid account details.',
    'Invalid attendance status',
    'Invalid cancellation.',
    'Invalid coverage mode.',
    'Invalid coverage period.',
    'Invalid credentials.',
    'Invalid historical coverage range.',
    'Invalid non-billable period.',
    'Invalid record.',
    'Invalid report identifier.',
    'Invalid report operation.',
    'Invalid report submission.',
    'Invalid request identifier.',
    'Invalid request.',
    'Invalid season range (maximum two years).',
    'JSON required.',
    'Legacy coverage can only be created by the CSV adapter.',
    'Legacy coverage is reserved for imported payments.',
    'Local passwords are disabled in public mode.',
    'Non-finite JSON number.',
    'Not found.',
    'OAuth unavailable.',
    'Object required.',
    'Pause enrollment is immutable.',
    'Payment enrollment is immutable.',
    'Record changed or missing. Reload and retry.',
    'Report not found.',
    'Request identifier already used for a different change. Reopen the form.',
    'Request too large or empty.',
    'Sign in required.',
    'Time must be local HH:MM.',
    'Too many attempts.',
    'Too many pending sign-ins.',
    'Unexpected host.',
    'Unexpected origin.',
    'Use a Gmail or Google Workspace identity for first sign-in.',
    'Use another admin to change your own permissions.',
    'Validate the batch before applying it.',
    'Verified Google identity required.',
    'Void a payment without changing its original details.',
    'Voided payments are immutable. Record a replacement if necessary.',
))

class DiagnosticError(ValueError):
    """Safe, user-facing recorder error."""


def route(path):
    return path if path in KNOWN_ROUTES else '<unknown>'


def setup_logging():
    """Single server process owns the rotating file; stdout remains useful in Docker."""
    if any(not isinstance(h, logging.NullHandler) for h in LOG.handlers):
        return
    fmt = logging.Formatter('%(message)s')
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    LOG.addHandler(stream)
    try:
        directory = db.DATA / 'diagnostics' / 'logs'
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.parent.chmod(0o700)
        directory.chmod(0o700)
        path = directory / 'application.jsonl'
        handler = RotatingFileHandler(path, maxBytes=2 * 1024 * 1024, backupCount=4, encoding='utf-8')
        path.chmod(0o600)
        handler.setFormatter(fmt)
        LOG.addHandler(handler)
    except OSError:
        event('logging.file_unavailable', 'WARNING')


def event(name, level='INFO', **fields):
    """Call with known event names and sanitized fields only, never arbitrary exceptions."""
    entry = {'ts': dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds'), 'level': level, 'event': name, 'version': VERSION, **fields}
    LOG.log(getattr(logging, level), json.dumps(entry, ensure_ascii=True, separators=(',', ':')))


def safe_stack(exc):
    # No exception message, source line, local variables, absolute path or user input.
    return [{'file': os.path.basename(f.filename), 'function': f.name, 'line': f.lineno}
            for f in traceback.extract_tb(exc.__traceback__)[-12:]]


def metrics():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {'process_cpu_seconds': round(time.process_time(), 4), 'process_peak_rss_kib': usage.ru_maxrss,
            'threads': threading.active_count(), 'disk_free_bytes': shutil.disk_usage(db.DATA).free,
            'database_bytes': db.DB.stat().st_size if db.DB.exists() else 0}


def safe_fields(data):
    result = {}
    if not isinstance(data, dict):
        return result
    for key in FIELDS & data.keys():
        value = data[key]
        if key in ENUM:
            if isinstance(value, str) and value in ENUM[key]: result[key] = value
        elif key == 'id' or key.endswith('_id'):
            if isinstance(value, str) and ID.fullmatch(value): result[key] = value
            elif value is None: result[key] = None
        elif key in ('date','start','end','period_start','period_end'):
            if isinstance(value, str) and (not value or DATE.fullmatch(value)): result[key] = value
        elif key == 'time':
            if isinstance(value, str) and CLOCK.fullmatch(value): result[key] = value
        elif type(value) in (int, bool) and abs(value) <= 10**12:
            result[key] = value
        elif isinstance(value, str) and re.fullmatch(r'-?\d{1,12}', value):
            result[key] = value
    return result


def payload(data):
    item = CURRENT.get()
    if item is None: return
    if item['route'] == '/api/record':
        item['request'] = {**safe_fields(data), 'values': safe_fields(data.get('values'))}
    elif item['route'].startswith('/api/import/'):
        files = data.get('files')
        item['request'] = {'file_count': len(files) if isinstance(files, list) else None}
    elif item['route'] == '/api/users':
        item['request'] = {'account_change': True}


def response(status, data, size):
    item = CURRENT.get()
    if item is None: return
    item.update(status=status, response_bytes=size)
    if not isinstance(data, (dict, list)): return
    if status >= 400:
        # Validation messages can interpolate cell values; capture code and function trace, not raw text.
        item['response'] = {'error': True, 'status': status}
        if isinstance(data,dict) and isinstance(data.get('error'),str) and data['error'] in SAFE_ERRORS: item['response']['message']=data['error']
    elif item['route'] == '/api/record':
        item['response'] = safe_fields(data)
        if isinstance(data, dict) and data.get('ok') is True: item['response']['ok'] = True
    elif item['route'] in ('/api/state','/api/import','/api/help') and isinstance(data, dict):
        item['response'] = {'collection_counts': {k: len(v) for k,v in data.items() if isinstance(v, (list,dict))}}
    elif item['route'].startswith('/api/import/') and isinstance(data, dict):
        summary = data.get('summary', {})
        item['response'] = {'counts': {k:v for k,v in summary.items() if re.fullmatch(r'[a-z_]{1,64}',k) and type(v) is int}, 'applied': data.get('applied') is True}
    elif isinstance(data, list): item['response'] = {'count':len(data)}
    else: item['response'] = {'ok':True}


def prune():
    for key, capture in list(ACTIVE.items()):
        if time.monotonic() >= capture['deadline'] and not capture['inflight']:
            del ACTIVE[key]


def start(user, session_key):
    with LOCK:
        prune()
        if len(ACTIVE) >= MAX_ACTIVE or any(c['user_id']==user['id'] for c in ACTIVE.values()):
            raise DiagnosticError('A recording is already active for this account, or the recorder is busy. Cancel it or wait for expiry.')
        ident = db.uid()
        ACTIVE[ident] = {'id': ident, 'user_id':user['id'], 'role':user['role'], 'session':session_key,
                         'started':db.now(), 'clock':time.monotonic(), 'deadline':time.monotonic()+MAX_SECONDS,
                         'requests':[], 'bytes':0, 'inflight':0, 'count':0, 'truncated':False, 'initial_metrics':metrics()}
        return {'id':ident, 'expires_in':MAX_SECONDS, 'max_requests':MAX_REQUESTS}


def owned(ident, user, session_key):
    capture = ACTIVE.get(ident)
    if not capture or capture['user_id'] != user['id'] or capture['session'] != session_key or capture['role'] != user['role']:
        raise DiagnosticError('Recording not found or expired. Start a new recording.')
    return capture


def begin(ident, user, session_key, method, path, request_id, size):
    if path not in CAPTURE_ROUTES: return None
    with LOCK:
        prune()
        try: cap = owned(ident,user,session_key)
        except DiagnosticError: return None
        if cap.get('closing') or time.monotonic() >= cap['deadline'] or cap['count'] >= MAX_REQUESTS or cap['bytes'] >= MAX_CAPTURE_BYTES:
            cap['truncated'] = True
            return None
        cap['count'] += 1
        cap['inflight'] += 1
        item = {'sequence':cap['count'], 'request_id':request_id, 'route':path, 'method':method,
                'offset_ms':round((time.monotonic()-cap['clock'])*1000,2), 'request_bytes':size, 'functions':[]}
        return cap, item


def profile(item):
    """Thread-local call/return trace, no arguments, locals, return values or source."""
    clock = time.monotonic()
    def record(frame, kind, arg):
        if kind not in ('call','return') or frame.f_globals.get('__name__') not in MODULES or frame.f_code.co_name not in FUNCTIONS: return
        if len(item['functions']) >= 160:
            item['functions_truncated'] = True
            return
        item['functions'].append({'event':kind,'function':frame.f_globals['__name__']+'.'+frame.f_code.co_name,
                                  'line':frame.f_code.co_firstlineno,'ms':round((time.monotonic()-clock)*1000,3)})
    return record


def end(cap, item):
    encoded = json.dumps(item,ensure_ascii=True,separators=(',',':'))
    with LOCK:
        cap['inflight'] -= 1
        if cap['bytes'] + len(encoded) <= MAX_CAPTURE_BYTES:
            cap['requests'].append(item)
            cap['bytes'] += len(encoded)
        else: cap['truncated'] = True
        prune()


# Browser events are schema-restricted: only known UI actions, routes and numeric timings.
UI_ACTIONS = frozenset('click change submit view function api_start api_end api_failed js_error rejection start finish'.split())
UI_FUNCTIONS = frozenset('load render renderView indexState editForm detail showModal bindImport editUser'.split())
UI_FIELDS = frozenset('name class_name parent contact notes season_id code weekday time level classes price capacity active student_id group_id start end enrollment_id date coverage_mode period_start period_end modules lessons amount method void reason status email first_name last_name role enabled'.split())
UI_TARGETS = frozenset('dashboard students groups enrollments payments debts pauses calendar attendance exceptions seasons audit users help imports diagnostics nav edit detail grid gapPayment gapPause pause payment enroll att history close useredit audit refresh search season group form submit control importFiles importValidate importApply importClear deleteRecord logout'.split())

def browser_events(raw):
    if not isinstance(raw,list) or len(raw)>MAX_EVENTS: raise DiagnosticError('Invalid browser event list.')
    result=[]
    for entry in raw:
        if not isinstance(entry,dict) or not isinstance(entry.get('action'),str) or entry['action'] not in UI_ACTIONS: raise DiagnosticError('Invalid browser event.')
        row={'action':entry['action']}
        for key in ('ms','duration_ms','status','width','height','line','column'):
            value=entry.get(key)
            if type(value) in (int,float) and 0<=value<=10**8: row[key]=round(value,2)
        for key in ('page','target'):
            if isinstance(entry.get(key),str) and entry[key] in UI_TARGETS: row[key]=entry[key]
        if isinstance(entry.get('function'),str) and entry['function'] in UI_FUNCTIONS: row['function']=entry['function']
        if isinstance(entry.get('field'),str) and entry['field'] in UI_FIELDS: row['field']=entry['field']
        if isinstance(entry.get('entity'),str) and entry['entity'] in ENUM['table']: row['entity']=entry['entity']
        if isinstance(entry.get('record_id'),str) and ID.fullmatch(entry['record_id']): row['record_id']=entry['record_id']
        if entry.get('script') in ('app.js','guide.js','diagnostics.js'): row['script']=entry['script']
        if isinstance(entry.get('route'),str) and entry['route'] in CAPTURE_ROUTES: row['route']=entry['route']
        if isinstance(entry.get('request_id'),str) and ID.fullmatch(entry['request_id']): row['request_id']=entry['request_id']
        result.append(row)
    return result


def cancel(ident,user,session_key):
    with LOCK:
        owned(ident,user,session_key)
        ACTIVE.pop(ident,None)


def finish(c, ident, user, session_key, events, truncated=False):
    """Persist a completed capture and its notification atomically; repeat returns only receipt."""
    if c.execute('SELECT 1 FROM diagnostic_reports WHERE id=? AND actor=? AND session_key=?',(ident,user['id'],session_key)).fetchone():
        return {'id':ident,'submitted':True}
    with LOCK:
        cap=owned(ident,user,session_key)
        if time.monotonic() >= cap['deadline']: raise DiagnosticError('Recording expired. Start again.')
        if cap['inflight']: raise DiagnosticError('Requests are still running. Wait for them to finish and submit again.')
        if c.execute('SELECT count(*) FROM diagnostic_reports').fetchone()[0] >= MAX_REPORTS: raise DiagnosticError('Report storage is full. Ask an administrator to remove old reports.')
        items=sorted(cap['requests'],key=lambda x:x['sequence'])
        report={'format_version':1,'application_version':VERSION,'id':ident,'reporter_id':user['id'],'reporter_role':user['role'],
                'started_at':cap['started'],'finished_at':db.now(),'duration_ms':round((time.monotonic()-cap['clock'])*1000),
                'truncated':bool(cap['truncated'] or truncated or any(x.get('functions_truncated') for x in items)),'metrics_start':cap['initial_metrics'],'metrics_end':metrics(),
                'browser_events':browser_events(events),'requests':items,
                'notes':'Business field allowlist; response summaries only. Function return events do not distinguish exceptions. Process metrics include concurrent work.'}
        body=json.dumps(report,ensure_ascii=True,separators=(',',':'))
        client_errors=sum(x['action'] in ('api_failed','js_error','rejection') for x in report['browser_events'])
        c.execute('INSERT INTO diagnostic_reports(id,actor,role,session_key,created,started,duration_ms,request_count,error_count,browser_event_count,client_error_count,version,truncated,body) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (ident,user['id'],user['role'],session_key,report['finished_at'],cap['started'],report['duration_ms'],len(items),sum((x.get('status') or 0)>=400 for x in items),len(report['browser_events']),client_errors,VERSION,int(report['truncated']),body))
        # Freeze the report until the database transaction commits.
        cap['closing']=True
        return {'id':ident,'submitted':True}


def thaw(ident):
    with LOCK:
        if ident in ACTIVE: ACTIVE[ident].pop('closing',None)

def cancel_session(session_key):
    with LOCK:
        for key, cap in list(ACTIVE.items()):
            if cap['session']==session_key: ACTIVE.pop(key,None)

def cleanup():
    with LOCK: prune()

def discard(ident):
    with LOCK: ACTIVE.pop(ident,None)


def reports(c, user):
    return [dict(r) for r in c.execute('''SELECT r.id,r.created,r.started,r.role,r.duration_ms,r.request_count,r.error_count,r.browser_event_count,r.client_error_count,r.version,r.truncated,length(r.body) AS bytes,u.display_name AS reporter,
        EXISTS(SELECT 1 FROM diagnostic_receipts a WHERE a.report_id=r.id AND a.user_id=?) AS acknowledged
        FROM diagnostic_reports r JOIN user_directory u ON u.id=r.actor ORDER BY r.created DESC,r.id DESC''',(user['id'],))]




def notifications(c,user):
    """Return only the current administrator's unread count and newest unread receipt."""
    rows=c.execute("SELECT id FROM diagnostic_reports r WHERE NOT EXISTS(SELECT 1 FROM diagnostic_receipts a WHERE a.report_id=r.id AND a.user_id=?) ORDER BY r.created DESC,r.rowid DESC",(user['id'],)).fetchall()
    return {'unread':len(rows),'latest':rows[0][0] if rows else None}
