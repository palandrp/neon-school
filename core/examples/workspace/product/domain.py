"""Minimal domain policy; Core handles identity, authorization, replay, persistence and audit."""
import sys
from neon_core import db,records
from neon_core.errors import Error

def snapshot(c,role):return {'tasks':db.rows(c,'tasks')}
def check_request(table,ident,request_id,values):
    if not ident and not request_id:raise Error(400,'Request ID required.')
def check_delete(table):raise Error(400,'Task deletion is not supported.')
def validate(c,table,values,old):
    if set(values)-{'title','done'}:raise Error(400,'Invalid fields.')
    data={**(old or {}),**values};title=data.get('title');done=data.get('done',0)
    if not isinstance(title,str) or not 0<len(title.strip())<=120 or type(done) is not int or done not in (0,1):raise Error(400,'Invalid task.')
    return {'title':title.strip(),'done':done}
def after_write(c,table):pass
def handle(handler,path,method):
    return records.handle(handler,sys.modules[__name__]) if path=='/api/record' and method=='POST' else False
