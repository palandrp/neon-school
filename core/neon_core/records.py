"""Role-checked record writes, optimistic revision and persistent replay protection.
The trusted product policy owns field validation, delete rules and cross-record invariants.
"""
import json, uuid
from hashlib import sha256
from . import db,access
from .errors import Error

def handle(self, policy):
  d=self.payload();t=d.get('table');i=d.get('id');values=d.get('values',{});revision=d.get('rev');request_id=d.get('request_id')
  if t not in access.TABLES or not isinstance(values,dict) or (i is not None and not isinstance(i,str)):raise Error(400,'Invalid record.')
  if request_id is not None and (not isinstance(request_id,str) or len(request_id)!=36 or str(uuid.UUID(request_id))!=request_id):raise Error(400,'Invalid request identifier.')
  if i is not None and (not i or type(revision) is not int):raise Error(400,'A valid record revision is required.')
  self.record_table=t;self.record_operation='delete' if d.get('delete') else 'update' if i else 'create'
  fingerprint=sha256(json.dumps(d,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
  with db.transaction(True) as c:
   u=self.require(c,True)
   if t not in access.WRITE[u['role']]:raise Error(403,'Insufficient permissions.')
   previous=c.execute('SELECT fingerprint,result_json FROM write_requests WHERE user_id=? AND request_id=?',(u['id'],request_id)).fetchone() if request_id else None
   # Replay only an identical request for the same user; a reused ID with different content is a conflict.
   if previous:
    if previous['fingerprint']!=fingerprint:raise Error(409,'Request identifier already used for a different change. Reopen the form.')
    result=json.loads(previous['result_json'])
   else:
    policy.check_request(t,i,request_id,values)
    old=db.get(c,t,i) if i else None
    if i and (not old or revision!=old['rev']):raise Error(409,'Record changed or missing. Reload and retry.')
    if d.get('delete'):
     policy.check_delete(t)
     db.delete(c,t,i,u['id'],revision);result={'ok':True}
    else:
     clean=policy.validate(c,t,values,old)
     if i:clean['id']=i
     result=db.save(c,t,clean,u['id'],revision)[0]
    # Run cross-record invariants in the same transaction.
    policy.after_write(c,t)
    if request_id:c.execute('INSERT INTO write_requests VALUES(?,?,?,?)',(u['id'],request_id,fingerprint,json.dumps(result,ensure_ascii=False)))
  self.send(200,result);return True
