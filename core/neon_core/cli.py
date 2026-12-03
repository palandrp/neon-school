# Trusted host-only administration. CLI access is outside web RBAC; restrict shell and Docker access.
import argparse,getpass,json,os,re,sys,sqlite3,warnings
from . import db,access
from .config import PRODUCT,etl as get_etl
ROLES=access.ROLES
# Read both values before opening a write transaction. Never fall back to echoed input.
def confirmed_password():
 with warnings.catch_warnings():
  warnings.simplefilter('error',getpass.GetPassWarning)
  while True:
   try:
    first=getpass.getpass('Password (14–1024 characters): ')
    if not 14<=len(first)<=1024:
     print('Password must contain 14–1024 characters. Try again.',file=sys.stderr);continue
    second=getpass.getpass('Confirm password: ')
   except (EOFError,KeyboardInterrupt,getpass.GetPassWarning):
    raise ValueError('Password entry cancelled or hidden terminal input unavailable.') from None
   if first==second:return first
   print('Passwords do not match. Try again.',file=sys.stderr)
# Dispatch account provisioning, linked CSV import, backup, integrity check and offline restore.
def main():
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 a=sub.add_parser('user');a.add_argument('email');a.add_argument('role',choices=ROLES);a.add_argument('--local',action='store_true');a.add_argument('--disable',action='store_true')
 if PRODUCT.ETL:
  a=sub.add_parser('import');a.add_argument('folder');a.add_argument('--apply',action='store_true')
 sub.add_parser('backup');sub.add_parser('check');a=sub.add_parser('restore');a.add_argument('file')
 a=p.parse_args();db.init()
 # Update local credentials only when requested; protect last admin and invalidate affected sessions.
 if a.cmd=='user':
  email=a.email.strip().lower()
  if not re.fullmatch(r'[^\s@]+@[^\s@]+',email):raise ValueError('Invalid email')
  new_hash=db.password_hash(confirmed_password()) if a.local else None
  with db.transaction(True) as c:
   r=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone();before=dict(r) if r else None;pw=r['password'] if r else None
   if r and r['role']=='admin' and r['enabled'] and (a.role!='admin' or a.disable) and c.execute("SELECT count(*) FROM users WHERE role='admin' AND enabled=1").fetchone()[0]<=1:raise ValueError('At least one enabled admin is required.')
   if a.local:pw=new_hash
   i=r['id'] if r else db.uid();c.execute('INSERT INTO users(id,email,role,password,enabled) VALUES(?,?,?,?,?) ON CONFLICT(email) DO UPDATE SET role=excluded.role,password=excluded.password,enabled=excluded.enabled,rev=users.rev+1',(i,email,a.role,pw,int(not a.disable)));c.execute('DELETE FROM sessions WHERE user_id=?',(i,));db.audit(c,'local-cli','users',i,'update' if r else 'create',{k:before[k] for k in ('email','role','enabled')} if before else None,{'email':email,'role':a.role,'enabled':not a.disable});print('User saved.')
 # An applied CLI import takes a backup; preview uses the same rollback path as browser imports.
 elif a.cmd=='import':
  print(json.dumps(get_etl().import_folder(a.folder,apply=a.apply,backup=a.apply),indent=2))
 elif a.cmd=='backup':print(db.backup())
 elif a.cmd=='check':
  with db.transaction() as c:db.check_snapshot(c)
  print('ok; schema verified; foreign-key violations: 0')
 # Verify same-schema snapshot, back up current data, replace database contents and revoke sessions.
 elif a.cmd=='restore':
  from pathlib import Path
  path=Path(a.file).resolve()
  if path==db.DB.resolve():raise ValueError('Restore source must not be the live database.')
  src=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);dst=db.connect()
  try:
   version=src.execute('PRAGMA user_version').fetchone()[0]
   if version not in (*PRODUCT.LEGACY_VERSIONS,db.SCHEMA_VERSION):raise ValueError('Unsupported backup schema.')
   db.check_snapshot(src,version)
   db.backup();src.backup(dst);dst.execute('DELETE FROM sessions');dst.commit();print('Restored. Sessions revoked.')
  finally:src.close();dst.close()
  db.init()
def entrypoint():
 try:main()
 except (ValueError,sqlite3.Error,OSError,ArithmeticError,KeyError) as e:
  # Avoid exposing source cell contents on the terminal for unexpected parsing errors.
  print('Operation failed:',str(e) if isinstance(e,ValueError) and not isinstance(e,UnicodeError) else type(e).__name__,file=sys.stderr);sys.exit(1)

if __name__=="__main__":entrypoint()
