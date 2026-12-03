# Swimming domain rules: validated writes, eligible lesson schedules and role-filtered billing projections.
from datetime import date,timedelta,time
from decimal import Decimal
from calendar import monthrange
from collections import defaultdict
from . import db,access
class ValidationError(ValueError):pass
TABLES=access.TABLES
# Writable field schema: types are interpreted by validate; IDs, revisions and source metadata are server-owned.
FIELDS={'seasons':{'name':'str','start':'date','end':'date'},'students':{'name':'str','class_name':'opt','parent':'opt','contact':'opt','notes':'opt'},'groups':{'season_id':'ref:seasons','code':'str','weekday':'weekday','time':'time','level':'opt','classes':'opt','price':'int','capacity':'int','active':'bool'},'enrollments':{'student_id':'ref:students','group_id':'ref:groups','start':'date','end':'optional_date'},'exceptions':{'season_id':'ref:seasons','group_id':'nullable:groups','date':'date','reason':'opt'},'payments':{'enrollment_id':'ref:enrollments','date':'date','modules':'positive','lessons':'int','coverage_mode':'mode','period_start':'optional_date','period_end':'optional_date','amount':'int','method':'str','notes':'opt','void':'bool'},'pauses':{'enrollment_id':'ref:enrollments','start':'date','end':'date','reason':'str'},'attendance':{'enrollment_id':'ref:enrollments','date':'date','status':'status','notes':'opt'}}
WRITE=access.WRITE
# Normalize a partial write against old (if present) and enforce domain invariants. Caller owns transaction and authorization.
def validate(c,t,d,old=None):
 fields=FIELDS[t];out={}
 # Normalize period defaults and server-side payment constraints; never infer a new period from an earlier receipt.
 if t=='payments':
  d=dict(d);mode=d.get('coverage_mode',old['coverage_mode'] if old else 'monthly')
  d['coverage_mode']=mode
  if mode!='legacy':
   d['lessons']=0
   d['period_start']=d.get('period_start',old['period_start'] if old else '') or d.get('date',old['date'] if old else '')
   if mode=='monthly':
    n=d.get('modules',old['modules'] if old else 1);d['period_end']=monthly_end(d['period_start'],int(n))
  elif not old and not d.get('source_key'):raise ValidationError('Legacy coverage is reserved for imported payments.')
 for k,typ in fields.items():
  v=d.get(k,old.get(k) if old else '')
  if typ.startswith(('ref:','nullable:')):
   if not v and typ.startswith('nullable:'):v=None
   elif not isinstance(v,str) or not db.get(c,typ.split(':')[1],v):raise ValueError('Invalid reference: '+k)
  elif typ in ('int','positive','weekday','bool'):
   try:
    x=int(v)
    if isinstance(v,float) and v!=x:raise ValueError()
   except (TypeError,ValueError):raise ValueError('Invalid integer: '+k) from None
   if x<0 or x>1000000000 or (typ=='positive' and x<1) or (typ=='weekday' and x>6) or (typ=='bool' and x>1):raise ValueError('Out of range: '+k)
   v=x
  elif typ in ('date','optional_date'):
   if v or typ=='date':v=date.fromisoformat(v).isoformat()
   else:v=''
  elif typ=='time':
   parsed=time.fromisoformat(v)
   if parsed.tzinfo is not None or parsed.second or parsed.microsecond:raise ValueError('Time must be local HH:MM.')
   v=parsed.strftime('%H:%M')
  elif typ=='mode':
   if v not in ('monthly','custom','legacy'):raise ValidationError('Invalid coverage mode.')
  elif typ=='status':
   if v not in ('unknown','present','absent','excused'):raise ValueError('Invalid attendance status')
  else:
   if not isinstance(v,str):raise ValueError('Invalid text: '+k)
   v=v.strip()
   if len(v)>4000 or (typ=='str' and not v):raise ValueError('Invalid text: '+k)
  out[k]=v
 if t=='seasons' and not 0<=(date.fromisoformat(out['end'])-date.fromisoformat(out['start'])).days<=730:raise ValueError('Invalid season range (maximum two years).')
 if t=='groups' and old and old['season_id']!=out['season_id']:raise ValueError('Group season is immutable.')
 if t=='enrollments':
  if old and any(old[k]!=out[k] for k in ('student_id','group_id')):raise ValueError('Enrollment links are immutable.')
  if out['end'] and out['end']<out['start']:raise ValueError('End precedes start.')
 if t=='exceptions' and out['group_id'] and db.get(c,'groups',out['group_id'])['season_id']!=out['season_id']:raise ValueError('Group belongs to another season.')
 if t=='pauses':
  if out['end']<out['start'] or (date.fromisoformat(out['end'])-date.fromisoformat(out['start'])).days>730:raise ValidationError('Invalid non-billable period.')
  if old and old['enrollment_id']!=out['enrollment_id']:raise ValidationError('Pause enrollment is immutable.')
 if t=='payments':
  # Historical records may carry explicit credits and unresolved dates; new receipts require a valid interval.
  if out['coverage_mode']=='legacy':
   if out['lessons']<1:raise ValidationError('Imported credits must be positive.')
   if old and old['coverage_mode']!='legacy':raise ValidationError('Cannot change a payment into legacy mode.')
   if bool(out['period_start'])!=bool(out['period_end']) or (out['period_start'] and out['period_end']<out['period_start']):raise ValidationError('Invalid historical coverage range.')
  elif not out['period_start'] or not out['period_end'] or out['period_end']<out['period_start'] or (date.fromisoformat(out['period_end'])-date.fromisoformat(out['period_start'])).days>730:raise ValidationError('Invalid coverage period.')
  if old and old['enrollment_id']!=out['enrollment_id']:raise ValueError('Payment enrollment is immutable.')
  if old and old['void'] and any(old[k]!=out[k] for k in fields):raise ValueError('Voided payments are immutable. Record a replacement if necessary.')
  if old and out['void'] and any(old[k]!=out[k] for k in fields if k!='void'):raise ValueError('Void a payment without changing its original details.')
  # Check eligible dates and overlapping intervals against current persisted records before saving.
  if not out['void'] and (out['coverage_mode']!='legacy' or (old and any(old[k]!=out[k] for k in ('period_start','period_end')))):
   e=db.get(c,'enrollments',out['enrollment_id']);g=db.get(c,'groups',e['group_id']);season=db.get(c,'seasons',g['season_id'])
   eligible=[v for v in schedule(g,season,db.rows(c,'exceptions'))[1] if v>=e['start'] and (not e['end'] or v<=e['end'])]
   dates={v for v in eligible if out['period_start']<=v<=out['period_end']}
   if not dates:raise ValidationError('Coverage period contains no eligible lessons in this enrollment.')
   for p in c.execute('SELECT * FROM payments WHERE enrollment_id=? AND void=0',(e['id'],)):
    if p['enrollment_id']==e['id'] and not p['void'] and (not old or p['id']!=old['id']) and p['period_start'] and p['period_end'] and p['period_start']<=out['period_end'] and p['period_end']>=out['period_start']:raise ValidationError('Coverage overlaps an existing payment. Choose another period or correct the existing payment.')
  # Explicit historical lesson credits are retained for imported records.
  out['position']=old['position'] if old else c.execute('SELECT coalesce(max(position),0)+1 FROM payments').fetchone()[0]
 if t=='attendance':
  if old and any(old[k]!=out[k] for k in ('enrollment_id','date')):raise ValidationError('Attendance identity is immutable. Delete and create a corrected record.')
  e=db.get(c,'enrollments',out['enrollment_id']);g=db.get(c,'groups',e['group_id']);s=db.get(c,'seasons',g['season_id']);ex=db.rows(c,'exceptions')
  if out['date'] not in schedule(g,s,ex)[1] or out['date']<e['start'] or (e['end'] and out['date']>e['end']) or out['date']>db.today():raise ValueError('Attendance requires an eligible, non-cancelled, non-future lesson.')
 return out
# Return the inclusive end: clamped calendar-month anniversary minus one day (not a fixed 30-day duration).
def monthly_end(start,months):
 if not 1<=months<=24:raise ValidationError('Choose 1–24 months.')
 d=date.fromisoformat(start);y,m=divmod(d.year*12+d.month-1+months,12);anniversary=date(y,m+1,min(d.day,monthrange(y,m+1)[1]));return (anniversary-timedelta(days=1)).isoformat()
# Return (all scheduled dates, eligible dates) for one weekly group; season-wide or group exceptions cancel dates.
def schedule(g,s,exceptions):
 start=date.fromisoformat(s['start']);end=date.fromisoformat(s['end']);d=start+timedelta(days=(g['weekday']-start.weekday())%7);all_dates=[];eligible=[]
 excluded={x['date'] for x in exceptions if x['season_id']==s['id'] and x['group_id'] in (None,g['id'])}
 while d<=end:
  v=d.isoformat();all_dates.append(v)
  if v not in excluded:eligible.append(v)
  d+=timedelta(days=7)
 return all_dates,eligible
# Recheck persisted attendance after changes to schedule-related entities, before the transaction commits.
def check_attendance(c):
 # Calendar changes must not silently hide previously recorded attendance.
 data={t:db.rows(c,t) for t in ('seasons','groups','enrollments','exceptions','attendance')}
 seasons={s['id']:s for s in data['seasons']};groups={g['id']:g for g in data['groups']};enrollments={e['id']:e for e in data['enrollments']}
 eligible={g['id']:set(schedule(g,seasons[g['season_id']],data['exceptions'])[1]) for g in groups.values()}
 for a in data['attendance']:
  e=enrollments[a['enrollment_id']];d=a['date']
  if d not in eligible[e['group_id']] or d<e['start'] or (e['end'] and d>e['end']):raise ValidationError('Calendar change conflicts with recorded attendance. Resolve attendance records first.')
# Prevent calendar changes from orphaning an explicit, non-void receipt. Historical
# imported periods may already have unresolved coverage and remain reviewable.
def check_payment_coverage(c):
 seasons={s['id']:s for s in db.rows(c,'seasons')};groups={g['id']:g for g in db.rows(c,'groups')}
 enrollments={e['id']:e for e in db.rows(c,'enrollments')};exceptions=db.rows(c,'exceptions')
 eligible={g['id']:schedule(g,seasons[g['season_id']],exceptions)[1] for g in groups.values()}
 for p in c.execute("SELECT * FROM payments WHERE void=0 AND coverage_mode!='legacy'"):
  e=enrollments[p['enrollment_id']]
  if not any(max(e['start'],p['period_start'])<=d<=p['period_end'] and (not e['end'] or d<=e['end']) for d in eligible[e['group_id']]):
   raise ValidationError('Calendar change leaves a payment without eligible lessons. Correct or void the payment before changing the calendar.')
# Build a consistent in-memory projection from one read transaction. Never expose the unfiltered projection to a browser.
def snapshot(c,role='admin',asof=None):
 asof=asof or db.today();data={t:db.rows(c,t) for t in TABLES};season={s['id']:s for s in data['seasons']};groups={g['id']:g for g in data['groups']};students={s['id']:s for s in data['students']};ps=defaultdict(list);ats=defaultdict(dict)
 # Only non-voided payments participate in coverage; position gives stable historical ordering.
 for p in sorted(data['payments'],key=lambda p:(p['position'],p['id'])):
  if not p['void']:ps[p['enrollment_id']].append(p)
 for a in data['attendance']:ats[a['enrollment_id']][a['date']]=a['status']
 pauses=defaultdict(list)
 for p in data['pauses']:pauses[p['enrollment_id']].append(p)
 data['coverage']=[];data['schedules']={};data['payment_coverage']={};active=defaultdict(int)
 for g in groups.values():
  dates,eligible=schedule(g,season[g['season_id']],data['exceptions']);data['schedules'][g['id']]={'dates':dates,'eligible':eligible}
 for e in data['enrollments']:
  g=groups[e['group_id']];sch=data['schedules'][g['id']];within=[d for d in sch['eligible'] if d>=e['start'] and (not e['end'] or d<=e['end'])];past=sum(d<=asof for d in within);covered=set()
  for p in ps[e['id']]:
   dates=[d for d in within if p['period_start'] and p['period_end'] and p['period_start']<=d<=p['period_end']];overlap=bool(covered.intersection(dates));covered.update(dates)
   data['payment_coverage'][p['id']]={'start':p['period_start'] or None,'end':p['period_end'] or None,'dates':dates,'overlap':overlap}
  # Paid dates take precedence over approved waivers; elapsed eligible dates in neither set are due.
  paused={d for d in within if any(x['start']<=d<=x['end'] for x in pauses[e['id']])}-covered
  due=[d for d in within if d<=asof and d not in covered and d not in paused];due_set=set(due);debt=len(due);rate=Decimal(g['price'])/5
  # Group adjacent unpaid lesson dates by calendar month, breaking at a paid/waived eligible date.
  gaps=[];ongoing=False
  for d in within:
   if d in due_set:
    if not gaps or not ongoing or gaps[-1]['start'][:7]!=d[:7]:gaps.append({'start':d,'end':d,'dates':[]})
    gaps[-1]['end']=d;gaps[-1]['dates'].append(d);ongoing=True
   else:ongoing=False
  for gap in gaps:gap['amount']=str(rate*len(gap['dates']))
  s=season[g['season_id']];status='ended' if min(e['end'] or s['end'],s['end'])<asof else 'planned' if max(e['start'],s['start'])>asof else 'inactive' if not g['active'] else 'active';active[g['id']]+=status=='active';cells={d:('cancelled' if d not in sch['eligible'] else 'outside' if d not in within else 'paid' if d in covered else 'waived' if d in paused else 'due' if d<=asof else 'future') for d in sch['dates']}
  paid_dates=sorted(covered);x={'id':e['id'],'student_id':e['student_id'],'group_id':g['id'],'status':status,'past':past,'paid':len(covered),'debt_lessons':debt,'debt_amount':str(rate*debt),'remaining':sum(d>asof for d in covered),'paid_through':paid_dates[-1] if paid_dates else None,'debt_periods':gaps,'waived_dates':sorted(paused),'cells':cells,'attendance':ats[e['id']]};data['coverage'].append(x)
 for g in data['groups']:g['enrolled']=active[g['id']];g['free']=g['capacity']-g['enrolled']
 # Redact on the server, including hidden fields and derived values, before serializing state.
 if not access.can_read(role,'contacts'):
  for s in data['students']:
   for k in ('parent','contact','notes','source_id'):s.pop(k,None)
 # Do not leak coverage, tariffs, waivers or debt through secondary projections or calendar colors.
 if not access.can_read(role,'finance'):
  for g in data['groups']:g.pop('price',None)
  data['payments']=[];data['pauses']=[];data['payment_coverage']={}
  for x in data['coverage']:
   for k in ('paid','debt_lessons','debt_amount','remaining','paid_through','debt_periods','waived_dates'):x.pop(k,None)
   x['cells']={d:('eligible' if v in ('paid','due','future','waived') else v) for d,v in x['cells'].items()}
 data['asof']=asof;return data
