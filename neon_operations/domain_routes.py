"""Operations adapter for Core's record and snapshot contracts."""
import sys
from . import pool
from neon_core import records
from neon_core.errors import Error

def snapshot(c,role):return pool.snapshot(c,role)

def check_request(table,ident,request_id,values):
    if table=='payments' and not ident and not request_id:raise Error(400,'A request identifier is required for new payments.')

def check_delete(table):
    if table not in ('exceptions','attendance','pauses'):raise Error(400,'Deletion not permitted; end enrollment, deactivate group or void payment instead.')

def validate(c,table,values,old):
    if table=='payments' and not old and values.get('coverage_mode')=='legacy':raise Error(400,'Legacy coverage can only be created by the CSV adapter.')
    return pool.validate(c,table,values,old)

def after_write(c,table):
    if table in ('seasons','groups','enrollments','exceptions'):
        pool.check_attendance(c);pool.check_payment_coverage(c)

def handle(handler,path,method):
    if path!='/api/record' or method!='POST':return False
    try:return records.handle(handler,sys.modules[__name__])
    except pool.ValidationError as exc:raise Error(400,str(exc)) from None
