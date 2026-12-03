"""Shared system policy; domain policy is contributed by the product manifest."""
from .config import PRODUCT
ROLES=PRODUCT.ROLES
TABLES=PRODUCT.TABLES
WRITE=PRODUCT.WRITE
ALL=frozenset(ROLES)
ADMIN=frozenset({'admin'})
READ={**PRODUCT.READ,'account_audit':ADMIN,'accounts':ADMIN,'diagnostic_submit':ALL,'diagnostic_admin':ADMIN}
READ.setdefault('module_audit',ADMIN)
def can_read(role,scope):return role in READ[scope]
def matrix():
 items=list(PRODUCT.PERMISSIONS)+[('View module change history',READ['module_audit']),('View account change history',ADMIN),('Manage accounts and roles',ADMIN)]
 if PRODUCT.ETL:items.append(('Validate and apply linked workbook imports',READ['imports']))
 items.extend([('Record and submit a diagnostic report',ALL),('View, download, acknowledge and delete diagnostic reports',ADMIN)])
 return {'roles':list(ROLES),'permissions':[{'label':label,'allowed':{r:r in allowed for r in ROLES}} for label,allowed in items]}
