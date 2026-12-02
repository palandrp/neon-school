# Single-process HTTP transport: identity, authorization, JSON contracts and static application assets.
import sys,os,json,time,hashlib,secrets,base64,sqlite3,threading,uuid,urllib.parse as url,urllib.request as req
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from . import db,pool,access,import_ui,diagnostics as diag
ROOT=Path(__file__).resolve().parents[1]/'static'
# Exactly one configured origin is active. Public mode requires HTTPS and OAuth credentials.
PORT=int(os.getenv('PORT','8080'));BASE=os.getenv('PUBLIC_URL','').rstrip('/');LOCAL=os.getenv('LOCAL_URL','http://localhost:8080').rstrip('/');ORIGIN=BASE or LOCAL
HOST=url.urlsplit(ORIGIN).netloc;SECURE=bool(BASE);CLIENT=os.getenv('GOOGLE_CLIENT_ID','');SECRET=os.getenv('GOOGLE_CLIENT_SECRET','');ORG=os.getenv('ORG_NAME','NEON // Operations');OAUTH=bool(BASE and CLIENT and SECRET)
if BASE and (url.urlsplit(BASE).scheme!='https' or not HOST or any((url.urlsplit(BASE).path,url.urlsplit(BASE).query,url.urlsplit(BASE).fragment,url.urlsplit(BASE).username,url.urlsplit(BASE).password)) or not OAUTH):raise RuntimeError('Public mode requires HTTPS origin and Google OAuth credentials.')
if not BASE and (url.urlsplit(LOCAL).scheme!='http' or url.urlsplit(LOCAL).hostname not in ('localhost','127.0.0.1','::1') or any((url.urlsplit(LOCAL).path,url.urlsplit(LOCAL).query,url.urlsplit(LOCAL).fragment,url.urlsplit(LOCAL).username,url.urlsplit(LOCAL).password))):raise RuntimeError('Local mode must use loopback.')
# Process-local import serialization, OAuth state and sign-in throttling; not shared across replicas.
IMPORT_LOCK=threading.Lock();LOCK=threading.Lock();PENDING={};ATTEMPTS=[]
# Hash opaque tokens before storing them in the session table.
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
# Reject duplicate JSON keys instead of accepting an ambiguous write payload.
def unique_object(pairs):
 result={}
 for key,value in pairs:
  if key in result:raise ValueError('Duplicate JSON key.')
  result[key]=value
 return result
def reject_constant(value):raise ValueError('Non-finite JSON number.')
# Bound sign-in initiations across the process using a rolling one-minute window.
def allowed_attempt():
 with LOCK:
  cutoff=time.time()-60;ATTEMPTS[:]=[x for x in ATTEMPTS if x>cutoff]
  if len(ATTEMPTS)>=30:return False
  ATTEMPTS.append(time.time());return True
# Explicit HTTP status/message pair for expected request failures.
class Error(Exception):
 def __init__(self,status,message):self.status=status;self.message=message
# Bound concurrent request threads; release a slot even when request handling fails.
class Server(ThreadingHTTPServer):
 def handle_error(self,request,client_address):
  exc=sys.exc_info()[1];diag.event('http.transport_error','ERROR',error_type=type(exc).__name__,stack=diag.safe_stack(exc))
 daemon_threads=True;request_queue_size=64;slots=threading.BoundedSemaphore(40)
 def process_request(self,sock,addr):
  if not self.slots.acquire(False):self.shutdown_request(sock);return
  try:super().process_request(sock,addr)
  except BaseException:self.slots.release();raise
 def process_request_thread(self,*a):
  try:super().process_request_thread(*a)
  finally:self.slots.release()
# Route only known assets and API paths; data access remains behind authenticated server checks.
class Handler(BaseHTTPRequestHandler):
 server_version='neon-operations';sys_version='';protocol_version='HTTP/1.0'
 def setup(self):super().setup();self.connection.settimeout(15)
 def log_message(self,*a):pass
 # Apply common no-store and browser security headers to every response.
 def send(self,status,body=b'',ctype='application/json; charset=utf-8',headers=()):
  original=body
  if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
  self.response_status=status;self.response_size=len(body);diag.response(status,original,len(body))
  self.send_response(status);self.send_header('X-Request-ID',getattr(self,'request_id',''));self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
  if SECURE:self.send_header('Strict-Transport-Security','max-age=31536000')
  for k,v in headers:self.send_header(k,v)
  self.end_headers();self.wfile.write(body)
 def cookie(self,k):
  c=SimpleCookie();c.load(self.headers.get('Cookie',''));return c[k].value if k in c else ''
 def cookie_header(self,k,v,age):return ('Set-Cookie',f'{k}={v}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}'+('; Secure' if SECURE else ''))
 def redirect(self,where,headers=()):self.send(303,b'',headers=[('Location',where),*headers])
 # Resolve an unexpired token for an enabled user in the active authentication mode.
 def session(self,c):
  tok=self.cookie('neon_operations_session')
  if not tok:return None
  r=c.execute('SELECT u.id,u.email,u.role,u.first_name,u.last_name,u.display_name,s.csrf FROM sessions s JOIN user_directory u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.enabled=1 AND s.auth_mode=?',(digest(tok),int(time.time()),'oauth' if BASE else 'local')).fetchone();return dict(r) if r else None
 # Require a current session and, for state changes, a matching CSRF token.
 def require(self,c,csrf=False):
  u=self.session(c)
  if not u:raise Error(401,'Sign in required.')
  if csrf and not secrets.compare_digest(u['csrf'],self.headers.get('X-CSRF-Token','')):raise Error(403,'Invalid CSRF token.')
  self.actor_role=u['role']
  return u
 # Rotate the browser session, store only its digest and issue a mode-bound eight-hour cookie.
 def new_session(self,c,u):
  token=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<? OR token=?',(int(time.time()),digest(self.cookie('neon_operations_session'))));c.execute('INSERT INTO sessions(token,user_id,csrf,expires,auth_mode) VALUES(?,?,?,?,?)',(digest(token),u['id'],secrets.token_urlsafe(24),int(time.time())+28800,'oauth' if BASE else 'local'));return self.cookie_header('neon_operations_session',token,28800)
 # Read bounded JSON objects only; reject non-finite numbers and duplicate keys.
 def payload(self,limit=65536):
  if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise Error(415,'JSON required.')
  try:n=int(self.headers.get('Content-Length','0'))
  except ValueError:raise Error(400,'Invalid request.')
  if not 0<n<=limit:raise Error(413,'Request too large or empty.')
  try:d=json.loads(self.rfile.read(n),object_pairs_hook=unique_object,parse_constant=reject_constant)
  except (ValueError,UnicodeError,RecursionError):raise Error(400,'Invalid JSON.')
  if not isinstance(d,dict):raise Error(400,'Object required.')
  diag.payload(d)
  return d
 # Dispatch requests; use explicit methods and check Host/Origin before any protected operation.
 def handle_request(self,method):
  try:
   path=url.urlsplit(self.path).path
   if path=='/healthz' and method=='GET':
    with db.transaction() as c:c.execute('SELECT 1').fetchone()
    return self.send(200,{'ok':True})
   if self.headers.get('Host')!=HOST:raise Error(400,'Unexpected host.')
   if method!='GET' and self.headers.get('Origin')!=ORIGIN:raise Error(403,'Unexpected origin.')
   if method=='GET' and path in ('/','/app.js','/guide.js','/diagnostics.js','/style.css','/favicon.svg'):
    name={'/':'index.html','/app.js':'app.js','/guide.js':'guide.js','/diagnostics.js':'diagnostics.js','/style.css':'style.css','/favicon.svg':'favicon.svg'}[path];return self.send(200,(ROOT/name).read_bytes(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/guide.js':'text/javascript; charset=utf-8','/diagnostics.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8','/favicon.svg':'image/svg+xml'}[path])
   if method=='GET' and path=='/api/session':
    with db.transaction() as c:u=self.session(c)
    return self.send(200,{'user':u,'organization':ORG if u else 'NEON // Operations','oauth':OAUTH,'local':not BASE})
   if path=='/api/login' and method=='POST':
    if BASE:raise Error(403,'Local passwords are disabled in public mode.')
    if not allowed_attempt():raise Error(429,'Too many attempts.')
    d=self.payload();email=str(d.get('email','')).lower().strip();password=str(d.get('password',''))[:1024]
    with db.transaction(True) as c:
     u=c.execute('SELECT * FROM users WHERE email=? AND enabled=1',(email,)).fetchone()
     if not u or not db.verify(password,u['password']):raise Error(401,'Invalid credentials.')
     h=self.new_session(c,u)
    return self.send(200,{'ok':True},headers=[h])
   # Begin OAuth authorization-code flow with short-lived state and PKCE verifier.
   if path=='/auth/google' and method=='GET':
    if not OAUTH:raise Error(404,'OAuth unavailable.')
    if not allowed_attempt():raise Error(429,'Too many attempts.')
    state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    with LOCK:
     for k in list(PENDING):
      if PENDING[k][1]<time.time():PENDING.pop(k)
     if len(PENDING)>=500:raise Error(429,'Too many pending sign-ins.')
     PENDING[state]=(verifier,time.time()+300)
    query=url.urlencode(dict(client_id=CLIENT,redirect_uri=BASE+'/auth/callback',response_type='code',scope='openid email profile',state=state,code_challenge=challenge,code_challenge_method='S256',prompt='select_account'))
    return self.redirect('https://accounts.google.com/o/oauth2/v2/auth?'+query,[self.cookie_header('neon_operations_oauth',state,300)])
   # Consume state once, exchange code, verify Google identity and match a pre-authorized account.
   if path=='/auth/callback' and method=='GET':
    if not OAUTH:raise Error(404,'OAuth unavailable.')
    q=url.parse_qs(url.urlsplit(self.path).query);state=q.get('state',[''])[0];code=q.get('code',[''])[0]
    if not state or not code or not secrets.compare_digest(state,self.cookie('neon_operations_oauth')):raise Error(403,'Invalid OAuth state.')
    with LOCK:item=PENDING.pop(state,None)
    if not item or item[1]<time.time():raise Error(403,'Expired OAuth state.')
    try:
     with req.urlopen(req.Request('https://oauth2.googleapis.com/token',data=url.urlencode(dict(code=code,client_id=CLIENT,client_secret=SECRET,redirect_uri=BASE+'/auth/callback',grant_type='authorization_code',code_verifier=item[0])).encode()),timeout=10) as r:tokens=json.load(r)
     with req.urlopen(req.Request('https://openidconnect.googleapis.com/v1/userinfo',headers={'Authorization':'Bearer '+tokens['access_token']}),timeout=10) as r:profile=json.load(r)
    except Exception:raise Error(403,'Google sign-in failed.')
    if profile.get('email_verified') is not True or not profile.get('sub') or not profile.get('email'):raise Error(403,'Verified Google identity required.')
    with db.transaction(True) as c:
     u=c.execute('SELECT * FROM users WHERE email=? AND enabled=1',(profile['email'].lower(),)).fetchone()
     if not u or (u['google_sub'] and u['google_sub']!=profile['sub']):raise Error(403,'Account not authorized.')
     # Google is authoritative for Gmail and managed Workspace identities.
     if not u['google_sub'] and not (profile['email'].lower().endswith('@gmail.com') or profile.get('hd')):raise Error(403,'Use a Gmail or Google Workspace identity for first sign-in.')
     if not u['google_sub']:c.execute('UPDATE users SET google_sub=? WHERE id=?',(profile['sub'],u['id']));db.audit(c,u['id'],'users',u['id'],'link_google',None,{'linked':True})
     h=self.new_session(c,u)
    return self.redirect('/',[h,self.cookie_header('neon_operations_oauth','',0)])
   if path=='/api/logout' and method=='POST':
    with db.transaction(True) as c:self.require(c,True);c.execute('DELETE FROM sessions WHERE token=?',(digest(self.cookie('neon_operations_session')),))
    diag.cancel_session(digest('diagnostics:'+self.cookie('neon_operations_session')))
    return self.send(200,{'ok':True},headers=[self.cookie_header('neon_operations_session','',0)])
   if path.startswith('/api/diagnostics/') and path in diag.KNOWN_ROUTES:
    return self.diagnostic_route(path,method)
   # Serialize a role-filtered domain snapshot from a read transaction.
   if path=='/api/state' and method=='GET':
    with db.transaction() as c:u=self.require(c);data=pool.snapshot(c,u['role']);data['write']=sorted(pool.WRITE[u['role']]);data['role']=u['role']
    return self.send(200,data)
   if path=='/api/help' and method=='GET':
    with db.transaction() as c:u=self.require(c)
    return self.send(200,{'role':u['role'],**access.matrix()})
   if path=='/api/import' and method=='GET':
    with db.transaction() as c:
     u=self.require(c)
     if not access.can_read(u['role'],'imports'):raise Error(403,'Insufficient permissions.')
     history=[dict(r) for r in c.execute('SELECT i.id,i.at,coalesce(u.display_name,i.actor) AS actor,i.summary FROM imports i LEFT JOIN user_directory u ON i.actor=u.id ORDER BY i.at DESC,i.rowid DESC LIMIT 30')]
    for row in history:row['summary']=json.loads(row['summary'])
    return self.send(200,{'history':history})
   # Validate authorization before parsing uploads and again inside ETL; serialize browser import operations.
   if path in ('/api/import/preview','/api/import/apply') and method=='POST':
    # Recheck the current session and import scope inside the transaction to prevent stale authorization.
    def guard(c):
     u=self.require(c,True)
     if not access.can_read(u['role'],'imports'):raise Error(403,'Insufficient permissions.')
     return u
    with db.transaction() as c:u=guard(c)
    if not IMPORT_LOCK.acquire(False):raise Error(409,'Another import is running. Try again after it finishes.')
    try:
     d=self.payload(import_ui.MAX_BODY);apply=path.endswith('/apply')
     if set(d)!=({'files','preview_token'} if apply else {'files'}) or (apply and not isinstance(d['preview_token'],str)):raise Error(400,'Validate the batch before applying it.')
     try:result=import_ui.run(d['files'],u['id'],guard,d['preview_token'] if apply else None)
     except (ValueError,ArithmeticError,UnicodeError,KeyError) as exc:
      # Explicit ETL messages are useful; unexpected parser errors may contain private cell values.
      msg=str(exc)
      if not isinstance(exc,ValueError) or isinstance(exc,UnicodeError) or msg.startswith(('Invalid isoformat','invalid literal','time data','could not convert','substring not found')) or msg.endswith(' is not in list'):msg='Invalid source value. Check sheet headers, dates, weekdays and numeric fields.'
      raise Error(400,msg or 'Invalid source value.') from None
    finally:IMPORT_LOCK.release()
    return self.send(200,result)
   if path=='/api/users' and method=='GET':
    with db.transaction() as c:
     u=self.require(c)
     if not access.can_read(u['role'],'accounts'):raise Error(403,'Insufficient permissions.')
     result=[dict(x) for x in c.execute('SELECT * FROM user_directory ORDER BY display_name,email')]
    return self.send(200,result)
   # Account updates use optimistic revision and protect the last enabled admin; revoke affected sessions.
   if path=='/api/users' and method=='POST':
    d=self.payload()
    import re
    email=str(d.get('email','')).lower().strip();role=d.get('role');enabled=d.get('enabled');i=d.get('id')
    if len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+',email) or role not in pool.WRITE or enabled not in (0,1):raise Error(400,'Invalid account details.')
    with db.transaction(True) as c:
     u=self.require(c,True)
     if not access.can_read(u['role'],'accounts'):raise Error(403,'Insufficient permissions.')
     old=db.get(c,'users',i) if i else None
     if i and (not old or old['rev']!=d.get('rev')):raise Error(409,'Account changed; refresh.')
     if old and email!=old['email']:raise Error(400,'Account email cannot be changed.')
     if old and old['role']=='admin' and old['enabled'] and (role!='admin' or not enabled):
      if c.execute("SELECT count(*) FROM users WHERE role='admin' AND enabled=1").fetchone()[0]<=1:raise Error(409,'At least one enabled admin is required.')
      if i==u['id']:raise Error(409,'Use another admin to change your own permissions.')
     prior=c.execute('SELECT first_name,last_name FROM user_directory WHERE id=?',(i,)).fetchone() if old else None
     names={k:db.validate_name(d.get(k,prior[k] if prior else '')) for k in ('first_name','last_name')}
     if not i:i=db.uid()
     if old:c.execute('UPDATE users SET role=?,enabled=?,rev=rev+1 WHERE id=?',(role,enabled,i))
     else:c.execute('INSERT INTO users(id,email,role,enabled) VALUES(?,?,?,?)',(i,email,role,enabled))
     c.execute('INSERT INTO user_names(user_id,first_name,last_name) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name',(i,names['first_name'],names['last_name']))
     if old and (old['role']!=role or old['enabled']!=enabled):c.execute('DELETE FROM sessions WHERE user_id=?',(i,))
     db.audit(c,u['id'],'users',i,'update' if old else 'create',({**{k:old[k] for k in ('email','role','enabled')},**dict(prior)} if old else None),{'email':email,'role':role,'enabled':enabled,**names})
    return self.send(200,{'ok':True})
   # Return up to 100 newest audit entries below the cursor, with account entries restricted to admins.
   if path=='/api/audit' and method=='GET':
    with db.transaction() as c:
     u=self.require(c)
     if not access.can_read(u['role'],'module_audit'):raise Error(403,'Insufficient permissions.')
     q=url.parse_qs(url.urlsplit(self.path).query);entity=q.get('entity',[''])[0];i=q.get('id',[''])[0];before=int(q.get('before',['9223372036854775807'])[0]);params=[before];where='id<?'
     if entity:where+=' AND entity=?';params.append(entity)
     if i:where+=' AND entity_id=?';params.append(i)
     if not access.can_read(u['role'],'account_audit'):where+=" AND entity!='users'"
     a=[dict(x) for x in c.execute('SELECT a.*, coalesce(u.display_name,a.actor) AS actor_label FROM (SELECT * FROM audit WHERE '+where+' ORDER BY id DESC LIMIT 100) a LEFT JOIN user_directory u ON u.id=a.actor ORDER BY a.id DESC',params)]
    return self.send(200,a)
   # Validate the write envelope, then authorize and execute all record/audit/idempotency changes atomically.
   if path=='/api/record' and method=='POST':
    d=self.payload();t=d.get('table');i=d.get('id');values=d.get('values',{});revision=d.get('rev');request_id=d.get('request_id')
    if t not in pool.TABLES or not isinstance(values,dict) or (i is not None and not isinstance(i,str)):raise Error(400,'Invalid record.')
    if request_id is not None and (not isinstance(request_id,str) or len(request_id)!=36 or str(uuid.UUID(request_id))!=request_id):raise Error(400,'Invalid request identifier.')
    if i is not None and (not i or type(revision) is not int):raise Error(400,'A valid record revision is required.')
    self.record_table=t;self.record_operation='delete' if d.get('delete') else 'update' if i else 'create'
    fingerprint=digest(json.dumps(d,sort_keys=True,ensure_ascii=False))
    with db.transaction(True) as c:
     u=self.require(c,True)
     if t not in pool.WRITE[u['role']]:raise Error(403,'Insufficient permissions.')
     previous=c.execute('SELECT fingerprint,result_json FROM write_requests WHERE user_id=? AND request_id=?',(u['id'],request_id)).fetchone() if request_id else None
     # Replay only an identical request for the same user; a reused ID with different content is a conflict.
     if previous:
      if previous['fingerprint']!=fingerprint:raise Error(409,'Request identifier already used for a different change. Reopen the form.')
      result=json.loads(previous['result_json'])
     else:
      if t=='payments' and not i and not request_id:raise Error(400,'A request identifier is required for new payments.')
      old=db.get(c,t,i) if i else None
      if i and (not old or revision!=old['rev']):raise Error(409,'Record changed or missing. Reload and retry.')
      if d.get('delete'):
       if t not in ('exceptions','attendance','pauses'):raise Error(400,'Deletion not permitted; end enrollment, deactivate group or void payment instead.')
       db.delete(c,t,i,u['id'],revision);result={'ok':True}
      else:
       if t=='payments' and not old and values.get('coverage_mode')=='legacy':raise Error(400,'Legacy coverage can only be created by the CSV adapter.')
       clean=pool.validate(c,t,values,old)
       if i:clean['id']=i
       result=db.save(c,t,clean,u['id'],revision)[0]
      # Revalidate existing attendance before allowing a calendar-affecting write to commit.
      if t in ('seasons','groups','enrollments','exceptions'):
       pool.check_attendance(c);pool.check_payment_coverage(c)
      if request_id:c.execute('INSERT INTO write_requests VALUES(?,?,?,?)',(u['id'],request_id,fingerprint,json.dumps(result,ensure_ascii=False)))
    return self.send(200,result)
   raise Error(404,'Not found.')
  except Error as e:
   self.failure(e);self.send(e.status,{'error':e.message})
  except (pool.ValidationError,diag.DiagnosticError) as e:
   self.failure(e);self.send(400,{'error':str(e)})
  except (ValueError,TypeError,KeyError,OverflowError) as e:
   self.failure(e);self.send(400,{'error':'Invalid value or record validation failed.'})
  except sqlite3.IntegrityError as e:
   self.failure(e);self.send(409,{'error':'Duplicate or conflicting record; verify relationships.'})
  except (BrokenPipeError,ConnectionResetError) as e:self.failure(e)
  except Exception as exc:
   self.failure(exc);self.send(500,{'error':'Internal error. Reference: '+self.request_id})
 # Only error type and stack locations are recorded, not raw exception messages or source values.
 def failure(self,exc):
  self.error_type=type(exc).__name__;self.error_stack=diag.safe_stack(exc)
  item=diag.CURRENT.get()
  if item is not None:item.update(error_type=self.error_type,error_stack=self.error_stack)
 # Every diagnostic endpoint authenticates; admin read/download/ack/delete never rely on UI visibility.
 def diagnostic_route(self,path,method):
  action=path.rsplit('/',1)[-1]
  user_actions={'start','finish','cancel'};admin_actions={'reports','download','ack','delete','notifications'}
  if (method=='GET' and action not in {'reports','download','notifications'}) or (method=='POST' and action not in {'start','finish','cancel','ack','delete'}):raise Error(404,'Not found.')
  with db.transaction() as c:
   u=self.require(c,method=='POST')
   if not access.can_read(u['role'],'diagnostic_submit' if action in user_actions else 'diagnostic_admin'):raise Error(403,'Insufficient permissions.')
   if action=='reports':return self.send(200,{'reports':diag.reports(c,u),**diag.notifications(c,u)})
   if action=='notifications':return self.send(200,diag.notifications(c,u))
   if action=='download':
    ident=url.parse_qs(url.urlsplit(self.path).query).get('id',[''])[0]
    if not diag.ID.fullmatch(ident):raise Error(400,'Invalid report identifier.')
    row=c.execute('SELECT body FROM diagnostic_reports WHERE id=?',(ident,)).fetchone()
    if not row:raise Error(404,'Report not found.')
    content=row['body'].encode('utf-8')
    diag.event('diagnostic.download',report_id=ident,actor_id=u['id'],role=u['role'])
    return self.send(200,content,headers=[('Content-Disposition','attachment; filename="neon-operations-report-'+ident+'.json"')])
  d=self.payload(128*1024);session_key=digest('diagnostics:'+self.cookie('neon_operations_session'))
  if action=='start':
   if d:raise Error(400,'Empty object required.')
   result=diag.start(u,session_key);diag.event('diagnostic.start',report_id=result['id'],actor_id=u['id'],role=u['role']);return self.send(200,result)
  ident=d.get('id')
  if not isinstance(ident,str) or not diag.ID.fullmatch(ident):raise Error(400,'Invalid report identifier.')
  if action=='cancel':
   if set(d)!={'id'}:raise Error(400,'Invalid cancellation.')
   diag.cancel(ident,u,session_key);diag.event('diagnostic.cancel',report_id=ident,actor_id=u['id'],role=u['role']);return self.send(200,{'ok':True})
  try:
   with db.transaction(True) as c:
    u=self.require(c,True)
    if action=='finish':
     if set(d)!={'id','events','truncated'} or type(d['truncated']) is not bool:raise Error(400,'Invalid report submission.')
     result=diag.finish(c,ident,u,session_key,d['events'],d['truncated'])
    else:
     if not access.can_read(u['role'],'diagnostic_admin'):raise Error(403,'Insufficient permissions.')
     if set(d)!={'id'}:raise Error(400,'Invalid report operation.')
     if not c.execute('SELECT 1 FROM diagnostic_reports WHERE id=?',(ident,)).fetchone():raise Error(404,'Report not found.')
     if action=='ack':c.execute('INSERT OR IGNORE INTO diagnostic_receipts VALUES(?,?)',(ident,u['id']))
     elif action=='delete':c.execute('DELETE FROM diagnostic_reports WHERE id=?',(ident,))
     result={'ok':True}
  except BaseException:
   if action=='finish':diag.thaw(ident)
   raise
  if action=='finish':diag.discard(ident)
  diag.event('diagnostic.'+action,report_id=ident,actor_id=u['id'],role=u['role']);return self.send(200,result)
 # Per-request correlation and timing; the trace is enabled only for an authenticated opt-in recording.
 def observed_request(self,method):
  self.request_id=db.uid();self.response_status=0;self.response_size=0;self.error_type=None;self.error_stack=[]
  started=time.monotonic();cpu_started=time.process_time();cap=None;context=None;previous=None
  try:path=diag.route(url.urlsplit(self.path).path)
  except ValueError:path='<unknown>'
  try:
   size=min(2**63-1,max(0,int(self.headers.get('Content-Length','0'))))
  except (ValueError,OverflowError):size=0
  try:
   try:
    ident=self.headers.get('X-Diagnostic-Capture','')
    if path in diag.CAPTURE_ROUTES and diag.ID.fullmatch(ident) and self.headers.get('Host')==HOST and (method=='GET' or self.headers.get('Origin')==ORIGIN):
     with db.transaction() as c:
      u=self.session(c)
      if u and (method=='GET' or secrets.compare_digest(u['csrf'],self.headers.get('X-CSRF-Token',''))):
       cap=diag.begin(ident,u,digest('diagnostics:'+self.cookie('neon_operations_session')),method,path,self.request_id,size)
     if cap:
      context=diag.CURRENT.set(cap[1]);previous=sys.getprofile();sys.setprofile(diag.profile(cap[1]))
   except Exception as exc:
    if cap:
     sys.setprofile(previous)
     if context is not None:diag.CURRENT.reset(context)
     diag.end(*cap);cap=None
    diag.event('diagnostic.capture_unavailable','WARNING',error_type=type(exc).__name__)
   self.handle_request(method)
  finally:
   if cap:
    sys.setprofile(previous);diag.CURRENT.reset(context)
   elapsed=round((time.monotonic()-started)*1000,3)
   if cap:
    cap[1].update(duration_ms=elapsed,status=self.response_status,response_bytes=self.response_size,process_cpu_delta_ms=round((time.process_time()-cpu_started)*1000,3),process_peak_rss_kib=diag.resource.getrusage(diag.resource.RUSAGE_SELF).ru_maxrss,threads=threading.active_count())
    diag.end(*cap)
   if path!='/healthz' or self.response_status!=200:
    level='ERROR' if self.response_status>=500 or not self.response_status else 'WARNING' if self.response_status>=400 else 'INFO'
    fields=dict(request_id=self.request_id,method=method,route=path,status=self.response_status,duration_ms=elapsed,request_bytes=size,response_bytes=self.response_size)
    if self.error_type:fields['error_type']=self.error_type
    if hasattr(self,'actor_role'):fields['role']=self.actor_role
    if hasattr(self,'record_table'):fields.update(entity=self.record_table,operation=self.record_operation)
    if level=='ERROR' and self.error_stack:fields['stack']=self.error_stack
    diag.event('http.request',level,**fields)
 def do_GET(self):self.observed_request('GET')
 def do_POST(self):self.observed_request('POST')
# Check hourly for a due daily backup and prune snapshots older than retention, keeping at least seven.
def backups():
 while True:
  try:
   folder=db.DATA/'backups';files=sorted(folder.glob('*.sqlite3'))
   if not files or time.time()-files[-1].stat().st_mtime>=86400:
    db.backup();diag.event('backup.completed')
   files=sorted(folder.glob('*.sqlite3'))
   # Retain daily and manual snapshots for 30 days, at least seven snapshots.
   for f in files[:-7]:
    if time.time()-f.stat().st_mtime>30*86400:f.unlink()
  except Exception as exc:diag.event('backup.failed','ERROR',error_type=type(exc).__name__,stack=diag.safe_stack(exc))
  time.sleep(3600)
# Expire abandoned in-memory recordings even when the workspace is idle.
def clean_captures():
 while True:
  time.sleep(60);diag.cleanup()
# Invalidate all sessions across process restarts, including authentication mode changes.
def revoke_sessions_on_start():
 with db.transaction(True) as c:c.execute('DELETE FROM sessions')
# Initialize storage before accepting requests and start the background backup worker.
def public_proxy_listener():
 # The Funnel target must not exist in local-password mode, even with stale proxy state.
 proxy_port=int(os.getenv('PUBLIC_PROXY_PORT','0'))
 if not OAUTH or not proxy_port:return None
 if proxy_port==PORT:raise RuntimeError('Public proxy port must differ from primary port.')
 return Server(('127.0.0.1',proxy_port),Handler)
def main():
 os.umask(0o077);db.init();diag.setup_logging();revoke_sessions_on_start()
 with Server(('0.0.0.0',PORT),Handler) as primary:
  proxy=public_proxy_listener()
  if proxy:threading.Thread(target=proxy.serve_forever,daemon=True).start()
  diag.event('service.started',port=PORT,mode='public' if BASE else 'local',schema=db.SCHEMA_VERSION)
  threading.Thread(target=backups,daemon=True).start();threading.Thread(target=clean_captures,daemon=True).start()
  try:primary.serve_forever()
  finally:
   if proxy:proxy.shutdown();proxy.server_close()
if __name__=='__main__':main()
