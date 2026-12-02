# Persistence boundary: SQLite schema, transaction helpers, audit, credentials and online backups.
import os, sqlite3, json, secrets, hashlib, hmac, datetime as dt, pathlib, uuid
from contextlib import contextmanager, closing
from zoneinfo import ZoneInfo
# Resolve deployment configuration at import time. Tests replace DATA and DB with temporary paths.
DATA=pathlib.Path(os.getenv('DATA_DIR','data'))
DB=DATA/'neon-operations.sqlite3'
TZ=ZoneInfo(os.getenv('APP_TIMEZONE','Asia/Yerevan'))
# Business dates use the configured school timezone; audit timestamps are always UTC.
def today(): return dt.datetime.now(TZ).date().isoformat()
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def uid(): return uuid.uuid4().hex
# All business records use stable text IDs and optimistic revisions. Dates are ISO text; money is integer AMD.
SCHEMA='''
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','manager','finance','instructor','viewer')),password TEXT,google_sub TEXT UNIQUE,enabled INTEGER NOT NULL DEFAULT 1,rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL,auth_mode TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seasons(id TEXT PRIMARY KEY,name TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,rev INTEGER NOT NULL DEFAULT 1,CHECK(start<=end));
CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY,source_id TEXT UNIQUE,name TEXT NOT NULL,class_name TEXT NOT NULL DEFAULT '',parent TEXT NOT NULL DEFAULT '',contact TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY,season_id TEXT NOT NULL REFERENCES seasons(id),code TEXT NOT NULL,weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),time TEXT NOT NULL,level TEXT NOT NULL DEFAULT '',classes TEXT NOT NULL DEFAULT '',price INTEGER NOT NULL CHECK(price>=0),capacity INTEGER NOT NULL CHECK(capacity>=0),active INTEGER NOT NULL CHECK(active IN (0,1)),rev INTEGER NOT NULL DEFAULT 1,UNIQUE(season_id,code));
CREATE TABLE IF NOT EXISTS enrollments(id TEXT PRIMARY KEY,student_id TEXT NOT NULL REFERENCES students(id),group_id TEXT NOT NULL REFERENCES groups(id),start TEXT NOT NULL,end TEXT NOT NULL DEFAULT '',rev INTEGER NOT NULL DEFAULT 1,UNIQUE(student_id,group_id),CHECK(end='' OR start<=end));
CREATE TABLE IF NOT EXISTS exceptions(id TEXT PRIMARY KEY,season_id TEXT NOT NULL REFERENCES seasons(id),group_id TEXT REFERENCES groups(id),date TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',rev INTEGER NOT NULL DEFAULT 1);
CREATE UNIQUE INDEX IF NOT EXISTS exception_key ON exceptions(season_id,coalesce(group_id,''),date);
CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY,enrollment_id TEXT NOT NULL REFERENCES enrollments(id),date TEXT NOT NULL,modules INTEGER NOT NULL CHECK(modules>0),lessons INTEGER NOT NULL CHECK(lessons>=0),coverage_mode TEXT NOT NULL CHECK(coverage_mode IN ('monthly','custom','legacy')),period_start TEXT NOT NULL,period_end TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>=0),method TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '',void INTEGER NOT NULL DEFAULT 0 CHECK(void IN (0,1)),position INTEGER NOT NULL,source_key TEXT UNIQUE,rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS pauses(id TEXT PRIMARY KEY,enrollment_id TEXT NOT NULL REFERENCES enrollments(id),start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,rev INTEGER NOT NULL DEFAULT 1,CHECK(start<=end));
CREATE INDEX IF NOT EXISTS pause_enroll ON pauses(enrollment_id,start,end);
CREATE TABLE IF NOT EXISTS attendance(id TEXT PRIMARY KEY,enrollment_id TEXT NOT NULL REFERENCES enrollments(id),date TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('present','absent','excused','unknown')),notes TEXT NOT NULL DEFAULT '',rev INTEGER NOT NULL DEFAULT 1,UNIQUE(enrollment_id,date));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,actor TEXT NOT NULL,entity TEXT NOT NULL,entity_id TEXT NOT NULL,action TEXT NOT NULL,before_json TEXT,after_json TEXT);
CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY,at TEXT NOT NULL,actor TEXT NOT NULL,summary TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS enroll_group ON enrollments(group_id); CREATE INDEX IF NOT EXISTS enroll_student ON enrollments(student_id); CREATE INDEX IF NOT EXISTS payment_enroll ON payments(enrollment_id,position); CREATE INDEX IF NOT EXISTS attendance_enroll ON attendance(enrollment_id,date); CREATE INDEX IF NOT EXISTS audit_entity ON audit(entity,entity_id,id);

'''
# Each request/transaction owns its connection; foreign keys must be enabled on every connection.
def connect():
 c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=10000');return c
@contextmanager
# Write transactions acquire the SQLite writer lock before reading state; exceptions roll back all changes.
def transaction(write=False):
 c=connect()
 try:
  c.execute('BEGIN IMMEDIATE' if write else 'BEGIN');yield c;c.commit()
 except: c.rollback();raise
 finally:c.close()
# The development schema is initialized fresh; baseline and request tables support import reconciliation and retry safety.
SCHEMA_VERSION=5
SCHEMA += """
CREATE TABLE IF NOT EXISTS etl_baseline(entity TEXT NOT NULL, source_key TEXT NOT NULL, record_id TEXT NOT NULL, source_json TEXT NOT NULL, PRIMARY KEY(entity,source_key));
CREATE TABLE IF NOT EXISTS diagnostic_reports(id TEXT PRIMARY KEY,actor TEXT NOT NULL REFERENCES users(id),role TEXT NOT NULL,session_key TEXT NOT NULL,created TEXT NOT NULL,started TEXT NOT NULL,duration_ms INTEGER NOT NULL,request_count INTEGER NOT NULL,error_count INTEGER NOT NULL,browser_event_count INTEGER NOT NULL,client_error_count INTEGER NOT NULL,version TEXT NOT NULL,truncated INTEGER NOT NULL,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS diagnostic_receipts(report_id TEXT NOT NULL REFERENCES diagnostic_reports(id) ON DELETE CASCADE,user_id TEXT NOT NULL REFERENCES users(id),PRIMARY KEY(report_id,user_id));
CREATE TABLE IF NOT EXISTS write_requests(user_id TEXT NOT NULL REFERENCES users(id), request_id TEXT NOT NULL, fingerprint TEXT NOT NULL, result_json TEXT NOT NULL, PRIMARY KEY(user_id,request_id));
"""
# User names are presentation metadata; authentication and audit IDs remain unchanged.
SCHEMA_V4=SCHEMA
SCHEMA += """
CREATE TABLE IF NOT EXISTS user_names(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,first_name TEXT NOT NULL DEFAULT '',last_name TEXT NOT NULL DEFAULT '');
CREATE VIEW IF NOT EXISTS user_directory AS SELECT u.id,u.email,u.role,u.enabled,u.rev,u.google_sub IS NOT NULL AS linked,coalesce(n.first_name,'') AS first_name,coalesce(n.last_name,'') AS last_name,coalesce(nullif(trim(coalesce(n.first_name,'') || ' ' || coalesce(n.last_name,'')),''),u.email) AS display_name FROM users u LEFT JOIN user_names n ON n.user_id=u.id;
"""

def validate_name(value):
 if not isinstance(value,str) or len(value)>100 or any(ord(ch)<32 or 127<=ord(ch)<160 for ch in value):raise ValueError('Names must contain at most 100 characters and no control characters.')
 return value.strip()

# Initialize atomically; support the installed v4 schema without changing existing records.
def init():
 DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
 c=connect()
 try:
  c.execute('PRAGMA journal_mode=WAL');c.execute('BEGIN IMMEDIATE')
  version=c.execute('PRAGMA user_version').fetchone()[0]
  if version not in (0,4,SCHEMA_VERSION):raise ValueError('Unsupported database schema.')
  if version==4:
   check_schema(c,4)
   for statement in SCHEMA[len(SCHEMA_V4):].split(';'):
    if statement.strip():c.execute(statement)
   c.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
  if version==0:
   for statement in SCHEMA.split(';'):
    if statement.strip():c.execute(statement)
   c.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
  check_schema(c);c.commit();DB.chmod(0o600)
 except: c.rollback();raise
 finally:c.close()
# Table identifiers must come from trusted internal allowlists, never raw request strings.
def rows(c,t):return [dict(r) for r in c.execute(f'SELECT * FROM {t}')]
# Fetch a single record as a mutable dictionary; None means no such ID.
def get(c,t,i):
 r=c.execute(f'SELECT * FROM {t} WHERE id=?',(i,)).fetchone();return dict(r) if r else None
# Append before/after snapshots in the caller’s transaction. Never pass password or session secrets.
def audit(c,actor,t,i,action,before,after):
 c.execute('INSERT INTO audit(at,actor,entity,entity_id,action,before_json,after_json) VALUES(?,?,?,?,?,?,?)',(now(),actor,t,i,action,json.dumps(before,ensure_ascii=False) if before else None,json.dumps(after,ensure_ascii=False) if after else None))
# Upsert trusted, validated fields; optionally check rev, skip unchanged writes and append audit atomically.
def save(c,t,data,actor,expected=None):
 data=dict(data);i=data.setdefault('id',uid());old=get(c,t,i)
 if old and expected is not None and old['rev']!=expected:raise ValueError('Record changed; reload before editing.')
 if old and all(old.get(k)==v for k,v in data.items()):return old,False
 if old:
  data.pop('id');c.execute(f'UPDATE {t} SET '+','.join(k+'=?' for k in data)+',rev=rev+1 WHERE id=?',(*data.values(),i))
 else:c.execute(f'INSERT INTO {t} ('+','.join(data)+') VALUES ('+','.join('?' for _ in data)+')',tuple(data.values()))
 new=get(c,t,i);audit(c,actor,t,i,'update' if old else 'create',old,new);return new,True
# Require matching revision and rely on foreign keys to reject invalid deletion; audit the removed record.
def delete(c,t,i,actor,rev):
 old=get(c,t,i)
 if not old or old['rev']!=rev:raise ValueError('Record changed or missing.')
 c.execute(f'DELETE FROM {t} WHERE id=?',(i,));audit(c,actor,t,i,'delete',old,None)
# Store a random salt and scrypt digest, not the cleartext password.
def password_hash(p):
 s=secrets.token_hex(16);return s+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
# Compare the derived digest in constant time; absent local password means no local login.
def verify(p,stored):
 if not stored:return False
 s,h=stored.split(':');return hmac.compare_digest(h,hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex())
# Verify a trusted snapshot against the complete current schema, not just its version number.
def check_schema(c,version=SCHEMA_VERSION):
 if c.execute('PRAGMA user_version').fetchone()[0]!=version:raise ValueError('Incompatible backup schema version.')
 with closing(sqlite3.connect(':memory:')) as expected:
  expected.executescript(SCHEMA_V4 if version==4 else SCHEMA)
  query="SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
  if [tuple(r) for r in c.execute(query)]!=[tuple(r) for r in expected.execute(query)]:raise ValueError('Database schema does not match the application schema.')
def check_snapshot(c,version=SCHEMA_VERSION):
 check_schema(c,version)
 if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Database integrity check failed.')
# Use SQLite online backup, verify integrity and foreign keys, then atomically publish a private snapshot.
def backup():
 folder=DATA/'backups';folder.mkdir(exist_ok=True,mode=0o700);path=folder/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uid()[:8]+'.sqlite3');tmp=path.with_suffix('.tmp');src=connect();dst=sqlite3.connect(tmp)
 try:
  src.backup(dst)
  check_snapshot(dst)
 except BaseException:
  dst.close();src.close();tmp.unlink(missing_ok=True);raise
 else:dst.close();src.close()
 tmp.chmod(0o600);tmp.replace(path);return path
