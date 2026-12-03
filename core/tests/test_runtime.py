"""Run both the standalone runtime and an independent consumer in isolated processes."""
import json,os,pathlib,subprocess,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
PROBE=r"""
import os,threading,json,http.client,uuid
from neon_core import db,web,access
from neon_core.config import PRODUCT
assert PRODUCT.SLUG==os.environ['EXPECTED_SLUG']
db.init()
with db.transaction(True) as c:
    for role in PRODUCT.ROLES:
        c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)',(db.uid(),role+'@example.test',role,db.password_hash('synthetic-password-long')))
    db.check_snapshot(c)
s=web.Server(('127.0.0.1',0),web.Handler);web.HOST='localhost:'+str(s.server_address[1]);web.ORIGIN='http://'+web.HOST
thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
def call(path,body=None,cookie='',csrf=''):
    h={'Host':web.HOST,'Cookie':cookie}
    if body is not None:h.update({'Origin':web.ORIGIN,'Content-Type':'application/json','X-CSRF-Token':csrf})
    conn=http.client.HTTPConnection('127.0.0.1',s.server_address[1],timeout=5)
    try:
        conn.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),h)
        res=conn.getresponse();raw=res.read();headers=dict(res.getheaders());return res.status,json.loads(raw) if headers.get('Content-Type','').startswith('application/json') else raw,headers
    finally:conn.close()
def login(role):
    status,_,headers=call('/api/login',{'email':role+'@example.test','password':'synthetic-password-long'});assert status==200
    cookie=headers['Set-Cookie'].split(';')[0];status,d,_=call('/api/session',cookie=cookie);assert status==200;assert d['core_version'];return cookie,d['user']['csrf']
try:
    assert call('/api/state')[0]==401
    admin,csrf=login('admin');viewer,vcsrf=login('viewer')
    assert call('/api/users',cookie=viewer)[0]==403
    assert call('/api/diagnostics/reports',cookie=viewer)[0]==403
    status,policy,_=call('/api/help',cookie=admin);assert status==200 and policy['roles']==list(PRODUCT.ROLES)
    assert call('/api/import',cookie=admin)[0]==404
    status,html,_=call('/');assert status==200 and PRODUCT.TITLE.encode() in html and b'/core.js' in html
    assert call('/core.js')[0]==200 and call('/guide.js')[0]==200
    assert b'Swimming' not in html
    if PRODUCT.TABLES:
        assert call('/app.js')[0]==200
        editor,ecsrf=login('editor');body={'table':'tasks','request_id':str(uuid.uuid4()),'values':{'title':'Synthetic task'}}
        assert call('/api/record',body,viewer,vcsrf)[0]==403
        assert call('/api/record',body,editor,'bad')[0]==403
        status,task,_=call('/api/record',body,editor,ecsrf);assert status==200
        assert call('/api/record',body,editor,ecsrf)[1]==task
        state=call('/api/state',cookie=viewer)[1];assert len(state['tasks'])==1 and state['write']==[]
        edit={'table':'tasks','id':task['id'],'rev':task['rev'],'values':{'done':1}}
        assert call('/api/record',edit,editor,ecsrf)[0]==200
        assert call('/api/record',edit,editor,ecsrf)[0]==409
        assert call('/api/audit',cookie=editor)[0]==403
        assert len(call('/api/audit',cookie=admin)[1])==2
    else:
        assert call('/api/record',{},admin,csrf)[0]==404
        assert call('/api/state',cookie=admin)[1]['write']==[]
    # Diagnostic report lifecycle and private read boundary.
    capture=call('/api/diagnostics/start',{},viewer,vcsrf)[1]['id']
    result=call('/api/diagnostics/finish',{'id':capture,'events':[],'truncated':False},viewer,vcsrf);assert result[0]==200
    assert call('/api/diagnostics/notifications',cookie=admin)[1]['unread']==1
    assert call('/api/diagnostics/download?id='+capture,cookie=viewer)[0]==403
    assert call('/api/diagnostics/download?id='+capture,cookie=admin)[0]==200
    snap=db.backup();assert snap.is_file()
finally:
    s.shutdown();s.server_close();thread.join()
"""
class RuntimeTests(unittest.TestCase):
    def check_product(self,manifest,slug,cwd):
        with tempfile.TemporaryDirectory() as folder:
            env={**os.environ,'DATA_DIR':folder,'NEON_PRODUCT':manifest,'EXPECTED_SLUG':slug,'LOCAL_URL':'http://localhost:8080','PUBLIC_URL':'','GOOGLE_CLIENT_ID':'','GOOGLE_CLIENT_SECRET':'','NEON_PRODUCT_STATIC':str(cwd/'static'),'PYTHONPATH':str(ROOT)+os.pathsep+str(cwd)}
            result=subprocess.run([sys.executable,'-c',PROBE],cwd=cwd,env=env,text=True,capture_output=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    def test_standalone(self):self.check_product('neon_core.default_product','neon-core',ROOT)
    def test_independent_consumer(self):self.check_product('product.product','neon-workspace',ROOT/'examples/workspace')
    def test_incompatible_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder);(path/'bad.py').write_text('REQUIRES_CORE_API=99\n')
            env={**os.environ,'NEON_PRODUCT':'bad','PYTHONPATH':str(ROOT)+os.pathsep+folder}
            result=subprocess.run([sys.executable,'-c','import neon_core.config'],env=env,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0);self.assertIn('Incompatible NEON Core API',result.stderr)
