# HTTP integration tests using temporary databases, fictional users and a loopback server.
import tempfile,unittest,threading,json,http.client, pathlib, time, os, uuid
from neon_school import db,pool,web,diagnostics as diag
# Isolate each test from deployment configuration and exercise the same handler as the application.
class HTTPTests(unittest.TestCase):
 # Provision synthetic roles, a season and linked records before starting test assertions.
 def setUp(self):
  diag.ACTIVE.clear();self.tmp=tempfile.TemporaryDirectory();self.orig=(db.DATA,db.DB,web.HOST,web.ORIGIN,web.BASE,web.SECURE,web.OAUTH);db.DATA=pathlib.Path(self.tmp.name);db.DB=db.DATA/'neon-school.sqlite3';db.init()
  self.s=web.Server(('127.0.0.1',0),web.Handler);self.port=self.s.server_address[1];web.HOST='localhost:'+str(self.port);web.ORIGIN='http://'+web.HOST;web.BASE='';web.SECURE=False;web.OAUTH=False;web.ATTEMPTS.clear();self.thread=threading.Thread(target=self.s.serve_forever,daemon=True);self.thread.start()
  with db.transaction(True) as c:
   for role in ('admin','viewer','instructor','finance','manager'):
    c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)',(db.uid(),role+'@example.test',role,db.password_hash('synthetic-long-password')))
   def put(t,d):return db.save(c,t,pool.validate(c,t,d),'test')[0]
   season=put('seasons',{'name':'Demo','start':'2026-01-01','end':'2026-12-31'});student=put('students',{'name':'Synthetic Student','parent':'Example Guardian','contact':'private sample'});group=put('groups',{'season_id':season['id'],'code':'G1','weekday':0,'time':'16:00','price':10000,'capacity':10,'active':1});e=put('enrollments',{'student_id':student['id'],'group_id':group['id'],'start':'2026-01-01'});self.enrollment=e['id'];put('payments',{'enrollment_id':e['id'],'date':'2026-01-01','modules':1,'lessons':5,'amount':10000,'method':'Cash','void':0})
 # Restore module globals and remove the test database after stopping the server.
 def tearDown(self):
  self.s.shutdown();self.s.server_close();self.thread.join();db.DATA,db.DB,web.HOST,web.ORIGIN,web.BASE,web.SECURE,web.OAUTH=self.orig;self.tmp.cleanup()
 # Send JSON through the real HTTP handler with configurable cookie, origin, host and CSRF headers.
 def call(self,path,body=None,cookie='',csrf='',origin=None,host=None,capture=None):
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=3);h={'Host':host or web.HOST,'Cookie':cookie}
  if capture:h['X-Diagnostic-Capture']=capture
  if body is not None:h.update({'Content-Type':'application/json','Origin':origin or web.ORIGIN,'X-CSRF-Token':csrf})
  c.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),h);r=c.getresponse();data=r.read();status=r.status;headers=dict(r.getheaders());c.close();return status,json.loads(data) if data and headers.get('Content-Type','').startswith('application/json') else data,headers
 # Return the cookie and CSRF token for a synthetic role.
 def login(self,role):
  status,_,h=self.call('/api/login',{'email':role+'@example.test','password':'synthetic-long-password'});self.assertEqual(status,200);cookie=h['Set-Cookie'].split(';')[0];status,d,_=self.call('/api/session',cookie=cookie);self.assertEqual(status,200);return cookie,d['user']['csrf']
 def test_about_metadata(self):
  from neon_core import __version__,API_VERSION
  from neon_school import product
  self.assertNotIn('product_version',self.call('/api/session')[1])
  for role in product.ROLES:
   cookie,_=self.login(role);data=self.call('/api/session',cookie=cookie)[1]
   self.assertEqual(data['product_version'],product.VERSION)
   self.assertEqual(data['core_version'],__version__)
   self.assertEqual(data['core_api'],API_VERSION)
   self.assertEqual(data['schema_version'],product.SCHEMA_VERSION)
   self.assertEqual(data['product_description'],product.DESCRIPTION)
 def test_user_display_names_and_favicon(self):
  admin,ac=self.login('admin');finance,fc=self.login('finance')
  rows=self.call('/api/users',cookie=admin)[1];u=next(x for x in rows if x['role']=='finance')
  data={k:u[k] for k in ('id','email','rev','role','enabled')};data.update(first_name='  Example ',last_name='Person')
  self.assertEqual(self.call('/api/users',data,finance,fc)[0],403)
  self.assertEqual(self.call('/api/users',data,admin,ac)[0],200)
  self.assertEqual(self.call('/api/session',cookie=finance)[1]['user']['display_name'],'Example Person')
  self.assertEqual(self.call('/api/users',data,admin,ac)[0],409)
  status,r,_=self.call('/api/diagnostics/start',{},finance,fc);self.assertEqual(status,200)
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':r['id'],'events':[],'truncated':False},finance,fc)[0],200)
  self.assertEqual(self.call('/api/diagnostics/reports',cookie=admin)[1]['reports'][0]['reporter'],'Example Person')
  with db.transaction(True) as c:
   db.audit(c,u['id'],'payments','synthetic','update',None,{'amount':1});c.execute("INSERT INTO imports VALUES('name-test','now',?,'{}')",(u['id'],))
  self.assertEqual(self.call('/api/audit',cookie=admin)[1][0]['actor_label'],'Example Person')
  self.assertEqual(self.call('/api/import',cookie=admin)[1]['history'][0]['actor'],'Example Person')
  status,body,headers=self.call('/favicon.svg');self.assertEqual(status,200);self.assertEqual(headers['Content-Type'],'image/svg+xml');self.assertIn(b'<svg',body)
 def test_diagnostic_recording_access_and_privacy(self):
  import io,logging
  out=io.StringIO();handler=logging.StreamHandler(out);diag.LOG.addHandler(handler)
  try:
   # All roles can start, but only an admin can see any persisted report metadata or payload.
   self.assertEqual(self.call('/api/diagnostics/start',{})[0],401)
   for role in ('viewer','instructor','manager','finance'):
    cookie,csrf=self.login(role)
    self.assertEqual(self.call('/api/diagnostics/reports',cookie=cookie)[0],403)
    self.assertEqual(self.call('/api/diagnostics/notifications',cookie=cookie)[0],403)
    self.assertEqual(self.call('/api/diagnostics/start',{},cookie,'wrong')[0],403)
    status,r,_=self.call('/api/diagnostics/start',{},cookie,csrf);self.assertEqual(status,200,r)
    self.assertEqual(self.call('/api/diagnostics/cancel',{'id':r['id']},cookie,csrf)[0],200)
   reporter,csrf=self.login('finance');admin,ac=self.login('admin');other,oc=self.login('manager')
   status,r,_=self.call('/api/diagnostics/start',{},reporter,csrf);self.assertEqual(status,200,r);ident=r['id']
   self.assertEqual(self.call('/api/diagnostics/start',{},reporter,csrf)[0],400)
   self.assertEqual(self.call('/api/diagnostics/cancel',{'id':ident},other,oc)[0],400)
   self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[],'truncated':False},other,oc)[0],400)
   self.call('/api/state',cookie=other,capture=ident);self.call('/api/state',cookie=reporter)
   # A second login by the same user cannot attach to the first browser session.
   other_session,osc=self.login('finance');self.call('/api/state',cookie=other_session,capture=ident)
   self.assertEqual(self.call('/api/diagnostics/cancel',{'id':ident},other_session,osc)[0],400)
   status,data,h=self.call('/api/state?secret=QUERY_SECRET',cookie=reporter,capture=ident);self.assertEqual(status,200);self.assertTrue(diag.ID.fullmatch(h['X-Request-ID']))
   record={'table':'payments','request_id':str(uuid.uuid4()),'values':{'enrollment_id':self.enrollment,'date':'2026-01-01','modules':1,'amount':10000,'method':'Cash','notes':'PRIVATE_SENTINEL','void':0}}
   status,_,h=self.call('/api/record',record,reporter,csrf,capture=ident);self.assertEqual(status,400);rid=h['X-Request-ID']
   self.assertEqual(self.call('/api/diagnostics/notifications',cookie=admin)[1]['unread'],0)
   report={'id':ident,'events':[{'action':'api_end','route':'/api/record','status':400,'request_id':rid,'ms':42,'password':'BROWSER_SECRET','field':'notes','record_id':'INVALID_SECRET'},{'action':'js_error','script':'app.js','line':17}], 'truncated':False}
   self.assertEqual(self.call('/api/diagnostics/finish',report,reporter,csrf)[0],200)
   self.assertEqual(self.call('/api/diagnostics/finish',report,reporter,csrf)[0],200)
   for role in ('viewer','manager','instructor','finance'):
    cookie,token=self.login(role)
    self.assertEqual(self.call('/api/diagnostics/download?id='+ident,cookie=cookie)[0],403)
    self.assertEqual(self.call('/api/diagnostics/ack',{'id':ident},cookie,token)[0],403)
    self.assertEqual(self.call('/api/diagnostics/delete',{'id':ident},cookie,token)[0],403)
   status,listing,_=self.call('/api/diagnostics/reports',cookie=admin);self.assertEqual(status,200);self.assertEqual(len(listing['reports']),1);meta=listing['reports'][0];self.assertEqual(meta['request_count'],2);self.assertEqual(meta['error_count'],1);self.assertEqual(meta['client_error_count'],1);self.assertEqual(listing['unread'],1);self.assertNotIn('body',meta)
   status,body,headers=self.call('/api/diagnostics/download?id='+ident,cookie=admin);self.assertEqual(status,200);self.assertIn('attachment',headers['Content-Disposition']);self.assertEqual(body['id'],ident)
   self.assertEqual(body['requests'][1]['request_id'],rid);self.assertEqual(body['requests'][1]['request']['values']['amount'],10000);self.assertEqual(body['requests'][1]['response']['status'],400);self.assertTrue(any(f['function'].endswith('.validate') for f in body['requests'][1]['functions']));self.assertIn('metrics_end',body)
   self.assertEqual(body['browser_events'][1]['script'],'app.js')
   for secret in ('PRIVATE_SENTINEL','BROWSER_SECRET','QUERY_SECRET','INVALID_SECRET','synthetic-long-password',reporter,csrf):
    self.assertNotIn(secret,json.dumps(body));self.assertNotIn(secret,out.getvalue())
   self.assertIn(rid,out.getvalue())
   self.assertEqual(self.call('/api/diagnostics/ack',{'id':ident},admin,'bad')[0],403)
   self.assertEqual(self.call('/api/diagnostics/ack',{'id':ident},admin,ac)[0],200)
   self.assertEqual(self.call('/api/diagnostics/notifications',cookie=admin)[1]['unread'],0)
   with db.transaction(True) as c:c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)',(db.uid(),'otheradmin@example.test','admin',db.password_hash('synthetic-long-password')))
   status,_,h=self.call('/api/login',{'email':'otheradmin@example.test','password':'synthetic-long-password'});self.assertEqual(status,200);second=h['Set-Cookie'].split(';')[0]
   self.assertEqual(self.call('/api/diagnostics/notifications',cookie=second)[1]['unread'],1)
   # Report tables are protected by the same verified SQLite backup as the business ledger.
   import sqlite3
   with sqlite3.connect(db.backup()) as c:self.assertEqual(c.execute('SELECT count(*) FROM diagnostic_reports').fetchone()[0],1)
   self.assertEqual(self.call('/api/diagnostics/delete',{'id':ident},admin,ac)[0],200)
   self.assertEqual(self.call('/api/diagnostics/download?id='+ident,cookie=admin)[0],404)
   self.assertEqual(self.call('/api/diagnostics/notifications',cookie=second)[1]['unread'],0)
  finally:diag.LOG.removeHandler(handler)
 def test_diagnostic_limits_cancel_and_expiration(self):
  cookie,csrf=self.login('viewer');status,r,_=self.call('/api/diagnostics/start',{},cookie,csrf);self.assertEqual(status,200);ident=r['id']
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[{'action':[]}],'truncated':False},cookie,csrf)[0],400)
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[{'action':'click'}]*301,'truncated':False},cookie,csrf)[0],400)
  with diag.LOCK:diag.ACTIVE[ident]['inflight']=1
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[],'truncated':False},cookie,csrf)[0],400)
  with diag.LOCK:diag.ACTIVE[ident]['inflight']=0;diag.ACTIVE[ident]['deadline']=time.monotonic()-1
  diag.cleanup();self.assertNotIn(ident,diag.ACTIVE)
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[],'truncated':False},cookie,csrf)[0],400)
  status,r,_=self.call('/api/diagnostics/start',{},cookie,csrf);self.assertEqual(status,200);ident=r['id']
  from unittest.mock import patch
  with patch.object(diag,'MAX_REQUESTS',1):
   self.call('/api/state',cookie=cookie,capture=ident);self.call('/api/state',cookie=cookie,capture=ident)
  self.assertEqual(self.call('/api/diagnostics/finish',{'id':ident,'events':[],'truncated':False},cookie,csrf)[0],200)
  with db.transaction() as c:r=c.execute('SELECT request_count,truncated FROM diagnostic_reports WHERE id=?',(ident,)).fetchone();self.assertEqual(tuple(r),(1,1))
  status,r,_=self.call('/api/diagnostics/start',{},cookie,csrf);self.assertEqual(status,200);ident=r['id']
  self.assertEqual(self.call('/api/logout',{},cookie,csrf)[0],200);self.assertNotIn(ident,diag.ACTIVE)
 def test_web_import_preview_apply_and_access(self):
  import base64,csv,io
  from neon_school import etl
  fixtures={'groups':[etl.HEADERS['groups'],['G-IMPORT','Понедельник','16:00','Level','1','10000','4','Да']], 'students':[etl.HEADERS['students'],['IMP001','Import Example','1','','','']], 'enrollments':[etl.HEADERS['enrollments'],['Import Example','G-IMPORT','2027-01-01','']], 'calendar':[['Первый учебный день:','2027-01-01'],['Последний учебный день:','2027-06-30'],etl.HEADERS['calendar']], 'payments':[etl.HEADERS['payments'],['1','2027-01-01','Import Example','G-IMPORT','1','10000','Cash','5']]}
  files=[]
  for key,rows in fixtures.items():
   f=io.StringIO();csv.writer(f).writerows(rows);files.append({'name':key+'.csv','data':base64.b64encode(f.getvalue().encode()).decode()})
  payload={'files':files}
  for role in ('finance','viewer','instructor'):
   cookie,csrf=self.login(role);self.assertEqual(self.call('/api/import',cookie=cookie)[0],403);self.assertEqual(self.call('/api/import/preview',payload,cookie,csrf)[0],403)
  admin,csrf=self.login('admin');self.assertEqual(self.call('/api/import/preview',payload,admin,'bad')[0],403)
  self.assertEqual(self.call('/api/import/preview',{'files':files[:-1]},admin,csrf)[0],400)
  self.assertEqual(self.call('/api/import/preview',{'files':[dict(files[0],name='../groups.csv'),*files[1:]]},admin,csrf)[0],400)
  status,r,_=self.call('/api/import/preview',payload,admin,csrf);self.assertEqual(status,200,r);self.assertEqual(r['summary']['payments_changed'],1)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'students')),1);self.assertEqual(c.execute('SELECT count(*) FROM imports').fetchone()[0],0)
  token=r['preview_token'];manager,mcsrf=self.login('manager');self.assertEqual(self.call('/api/import/apply',dict(payload,preview_token=token),manager,mcsrf)[0],400)
  tampered=[dict(files[0],data=files[0]['data']+'AAAA'),*files[1:]];self.assertEqual(self.call('/api/import/apply',{'files':tampered,'preview_token':token},admin,csrf)[0],400)
  self.assertEqual(self.call('/api/record',{'table':'students','values':{'name':'Concurrent change'}},admin,csrf)[0],200)
  self.assertEqual(self.call('/api/import/apply',dict(payload,preview_token=token),admin,csrf)[0],400)
  status,r,_=self.call('/api/import/preview',payload,manager,mcsrf);self.assertEqual(status,200,r);token=r['preview_token']
  status,r,_=self.call('/api/import/apply',dict(payload,preview_token=token),manager,mcsrf);self.assertEqual(status,200,r);self.assertTrue(r['applied']);self.assertEqual(r['summary']['payments_changed'],1)
  self.assertEqual(self.call('/api/import/apply',dict(payload,preview_token=token),manager,mcsrf)[0],400)
  self.assertEqual(len(list((db.DATA/'backups').glob('*.sqlite3'))),1)
  status,r,_=self.call('/api/import/preview',payload,manager,mcsrf);self.assertEqual(status,200,r);self.assertEqual(r['summary']['payments_unchanged'],1)
  status,r,_=self.call('/api/import/apply',dict(payload,preview_token=r['preview_token']),manager,mcsrf);self.assertEqual(status,200,r)
  self.assertEqual(len(self.call('/api/import',cookie=manager)[1]['history']),2)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'payments')),2);self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchall())
 def test_auth_roles_csrf(self):
  self.assertEqual(self.call('/api/state')[0],401);self.assertEqual(self.call('/',host='wrong.example')[0],400)
  cookie,csrf=self.login('viewer');self.assertEqual(self.call('/api/record',{'table':'students','values':{'name':'New'}},cookie,csrf)[0],403);self.assertEqual(self.call('/api/audit',cookie=cookie)[0],403)
  cookie,csrf=self.login('instructor');status,d,_=self.call('/api/state',cookie=cookie);self.assertEqual(status,200);self.assertEqual(d['payments'],[]);self.assertNotIn('contact',d['students'][0]);self.assertNotIn('price',d['groups'][0]);self.assertEqual(self.call('/api/record',{'table':'attendance','values':{'enrollment_id':self.enrollment,'date':'2026-01-05','status':'present'}},cookie,csrf)[0],200)
  cookie,csrf=self.login('finance');self.assertEqual(self.call('/api/record',{'table':'payments','request_id':str(uuid.uuid4()),'values':{'enrollment_id':self.enrollment,'date':'2026-03-02','modules':1,'lessons':7,'amount':10000,'method':'Cash','void':0}},cookie,csrf)[0],200);self.assertEqual(self.call('/api/users',cookie=cookie)[0],403)
  cookie,csrf=self.login('admin');payload={'table':'students','values':{'name':'New'}};self.assertEqual(self.call('/api/record',payload,cookie,'bad')[0],403);self.assertEqual(self.call('/api/record',payload,cookie,csrf,origin='https://wrong.example')[0],403);status,d,_=self.call('/api/record',payload,cookie,csrf);self.assertEqual(status,200);self.assertEqual(self.call('/api/record',{'table':'students','id':d['id'],'rev':0,'values':{'name':'bad'}},cookie,csrf)[0],409)
  self.assertEqual(self.call('/api/users',{'email':'customer@example.test','role':'viewer','enabled':1},cookie,csrf)[0],200);self.assertEqual(self.call('/api/users',cookie=cookie)[0],200);self.assertEqual(self.call('/api/audit',cookie=cookie)[0],200);self.assertEqual(self.call('/api/logout',{},cookie,csrf)[0],200);self.assertEqual(self.call('/api/state',cookie=cookie)[0],401)
 def test_payment_retry_and_attendance_conflict(self):
  cookie,csrf=self.login('finance');payload={'table':'payments','request_id':str(uuid.uuid4()),'values':{'enrollment_id':self.enrollment,'date':'2026-03-02','modules':1,'lessons':5,'amount':10000,'method':'Cash','void':0}}
  status,a,_=self.call('/api/record',payload,cookie,csrf);self.assertEqual(status,200)
  status,b,_=self.call('/api/record',payload,cookie,csrf);self.assertEqual(status,200);self.assertEqual(a['id'],b['id'])
  payload['values']['amount']=20000;self.assertEqual(self.call('/api/record',payload,cookie,csrf)[0],409)
  del payload['request_id'];self.assertEqual(self.call('/api/record',payload,cookie,csrf)[0],400)
  cookie,csrf=self.login('admin');self.assertEqual(self.call('/api/record',{'table':'attendance','values':{'enrollment_id':self.enrollment,'date':'2026-01-05','status':'present'}},cookie,csrf)[0],200)
  with db.transaction() as c:g=db.rows(c,'groups')[0];s=db.rows(c,'seasons')[0];self.assertEqual(len(db.rows(c,'payments')),2)
  self.assertEqual(self.call('/api/record',{'table':'groups','id':g['id'],'rev':g['rev'],'values':{'weekday':1}},cookie,csrf)[0],400)
  self.assertEqual(self.call('/api/record',{'table':'exceptions','values':{'season_id':s['id'],'group_id':g['id'],'date':'2026-01-05'}},cookie,csrf)[0],400)
  with db.transaction() as c:self.assertEqual(db.get(c,'groups',g['id'])['weekday'],0);self.assertEqual(len(db.rows(c,'exceptions')),0)
 def test_period_and_waiver_permissions(self):
  finance,csrf=self.login('finance');payload={'table':'payments','request_id':str(uuid.uuid4()),'values':{'enrollment_id':self.enrollment,'date':'2026-12-01','modules':1,'amount':10000,'method':'Cash','void':0}}
  status,p,_=self.call('/api/record',payload,finance,csrf);self.assertEqual(status,200);self.assertEqual((p['period_start'],p['period_end']),('2026-12-01','2026-12-31'))
  payload['request_id']=str(uuid.uuid4());self.assertEqual(self.call('/api/record',payload,finance,csrf)[0],400)
  pause={'table':'pauses','values':{'enrollment_id':self.enrollment,'start':'2026-11-01','end':'2026-11-30','reason':'Approved absence'}}
  self.assertEqual(self.call('/api/record',pause,finance,csrf)[0],403)
  manager,csrf=self.login('manager');status,r,_=self.call('/api/record',pause,manager,csrf);self.assertEqual(status,200)
  instructor,csrf=self.login('instructor');status,state,_=self.call('/api/state',cookie=instructor);self.assertEqual(state['pauses'],[]);self.assertNotIn('waived_dates',state['coverage'][0]);self.assertNotIn('debt_periods',state['coverage'][0]);self.assertNotIn('waived',state['coverage'][0]['cells'].values());self.assertEqual(self.call('/api/record',pause,instructor,csrf)[0],403)
  manager,csrf=self.login('manager');self.assertEqual(self.call('/api/record',{'table':'pauses','id':r['id'],'rev':r['rev'],'delete':True},manager,csrf)[0],200)
 def test_calendar_cannot_orphan_receipt(self):
  cookie,csrf=self.login('manager')
  with db.transaction() as c:
   e=db.get(c,'enrollments',self.enrollment);audit_count=c.execute('SELECT count(*) FROM audit').fetchone()[0]
  status,result,_=self.call('/api/record',{'table':'enrollments','id':e['id'],'rev':e['rev'],'values':{'start':'2026-02-01'}},cookie,csrf)
  self.assertEqual(status,400);self.assertIn('payment without eligible lessons',result['error'])
  with db.transaction() as c:
   self.assertEqual(db.get(c,'enrollments',e['id']),e);self.assertEqual(c.execute('SELECT count(*) FROM audit').fetchone()[0],audit_count)
 def test_oauth_callback_mock_provider(self):
  from unittest.mock import patch
  from urllib.parse import urlsplit,parse_qs
  import io
  web.BASE='https://test.example';web.ORIGIN=web.BASE;web.HOST='test.example';web.SECURE=True;web.OAUTH=True
  def attempt(email,sub,verified=True):
   status,_,headers=self.call('/auth/google');self.assertEqual(status,303)
   state=parse_qs(urlsplit(headers['Location']).query)['state'][0];cookie=headers['Set-Cookie'].split(';')[0]
   responses=[io.BytesIO(json.dumps({'access_token':'fictional'}).encode()),io.BytesIO(json.dumps({'email':email,'sub':sub,'email_verified':verified,'hd':'example.test'}).encode())]
   with patch.object(web.req,'urlopen',side_effect=responses):
    return self.call('/auth/callback?code=fictional&state='+state,cookie=cookie)
  self.assertEqual(attempt('unknown@example.test','unknown')[0],403)
  self.assertEqual(attempt('admin@example.test','admin-sub',False)[0],403)
  status,_,headers=attempt('admin@example.test','admin-sub');self.assertEqual(status,303)
  # Two Set-Cookie headers are emitted; retrieve the persisted session from the actual callback below.
  with db.transaction() as c:
   self.assertEqual(c.execute("SELECT google_sub FROM users WHERE email='admin@example.test'").fetchone()[0],'admin-sub')
   self.assertEqual(c.execute("SELECT count(*) FROM sessions WHERE auth_mode='oauth'").fetchone()[0],1)
  self.assertEqual(attempt('admin@example.test','different-sub')[0],403)
 def test_oauth_fail_closed(self):
  cookie,_=self.login('admin')
  web.BASE='https://test.example';web.ORIGIN=web.BASE;web.HOST='test.example';web.SECURE=True;web.OAUTH=True
  self.assertEqual(self.call('/api/state',cookie=cookie)[0],401);self.assertEqual(self.call('/api/login',{'email':'admin@example.test','password':'synthetic-long-password'})[0],403);self.assertEqual(self.call('/auth/callback?code=invalid&state=invalid')[0],403);status,_,headers=self.call('/auth/google');self.assertEqual(status,303);self.assertIn('code_challenge_method=S256',headers['Location']);self.assertIn('Secure',headers['Set-Cookie']);self.assertIn('HttpOnly',headers['Set-Cookie'])
 def test_contextual_guide_asset(self):
  status,html,headers=self.call('/');self.assertEqual(status,200);self.assertIn(b'/guide.js',html);self.assertLess(html.index(b'/guide.js'),html.index(b'/app.js'));self.assertIn("script-src 'self'",headers['Content-Security-Policy'])
  status,script,headers=self.call('/guide.js');self.assertEqual(status,200);self.assertIn('javascript',headers['Content-Type']);self.assertIn(b'const GUIDE=',script);self.assertNotIn(b'Synthetic Student',script)
 def test_live_permission_matrix(self):
  from neon_school import access
  self.assertEqual(self.call('/api/help')[0],401)
  for role in access.ROLES:
   cookie,csrf=self.login(role);status,h,_=self.call('/api/help',cookie=cookie);self.assertEqual(status,200);self.assertEqual(h['role'],role);self.assertEqual(h['permissions'],access.matrix()['permissions'])
   status,state,_=self.call('/api/state',cookie=cookie);self.assertEqual(status,200);self.assertEqual(set(state['write']),access.WRITE[role]);self.assertEqual('contact' in state['students'][0],access.can_read(role,'contacts'));self.assertEqual('price' in state['groups'][0],access.can_read(role,'finance'))
   self.assertEqual(self.call('/api/users',cookie=cookie)[0],200 if access.can_read(role,'accounts') else 403)
   self.assertEqual(self.call('/api/audit',cookie=cookie)[0],200 if access.can_read(role,'module_audit') else 403)
 def test_concurrent_payment_replay_and_revocation(self):
  from concurrent.futures import ThreadPoolExecutor
  cookie,csrf=self.login('finance');payload={'table':'payments','request_id':str(uuid.uuid4()),'values':{'enrollment_id':self.enrollment,'date':'2026-03-02','modules':1,'lessons':5,'amount':10000,'method':'Cash','void':0}}
  with ThreadPoolExecutor(max_workers=6) as ex:results=list(ex.map(lambda _:self.call('/api/record',payload,cookie,csrf),range(6)))
  self.assertTrue(all(r[0]==200 for r in results));self.assertEqual(len({r[1]['id'] for r in results}),1)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'payments')),2);self.assertEqual(c.execute("SELECT count(*) FROM audit WHERE entity='payments'").fetchone()[0],2)
  web.revoke_sessions_on_start();self.assertEqual(self.call('/api/state',cookie=cookie)[0],401)
  cookie,csrf=self.login('finance');self.assertEqual(self.call('/api/record',payload,cookie,csrf)[1]['id'],results[0][1]['id'])
  r=results[0][1];self.assertEqual(self.call('/api/record',{'table':'payments','id':r['id'],'rev':r['rev'],'values':{'void':1,'amount':0}},cookie,csrf)[0],400)
  status,r,_=self.call('/api/record',{'table':'payments','id':r['id'],'rev':r['rev'],'values':{'void':1}},cookie,csrf);self.assertEqual(status,200);self.assertEqual(self.call('/api/record',{'table':'payments','id':r['id'],'rev':r['rev'],'values':{'amount':0}},cookie,csrf)[0],400)
if __name__=='__main__':unittest.main()
