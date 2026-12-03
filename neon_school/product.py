"""NEON Core product manifest; imported before runtime modules."""
from . import domain_access as policy, diagnostic_policy as diagnostics
SLUG='neon-school'
TITLE='NEON // School'
VERSION='0.3.3'
DESCRIPTION='School operations: enrollment, attendance, scheduling and billing.'
# Persistent identity retained for installed systems.
COOKIE_PREFIX='neon_operations'
DB_FILENAME='neon-operations.sqlite3'
TIMEZONE='Asia/Yerevan'
SCHEMA_VERSION=5
LEGACY_VERSIONS=(4,)
ROLES=policy.ROLES
TABLES=policy.TABLES
WRITE=policy.WRITE
READ=policy.READ
PERMISSIONS=policy.domain_matrix()
DOMAIN_SCHEMA="""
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
CREATE INDEX IF NOT EXISTS enroll_group ON enrollments(group_id);
CREATE INDEX IF NOT EXISTS enroll_student ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS payment_enroll ON payments(enrollment_id,position);
CREATE INDEX IF NOT EXISTS attendance_enroll ON attendance(enrollment_id,date);
"""
ADAPTER='neon_school.domain_routes'
ETL='neon_school.etl'
STATIC_ASSETS={'/app.js':'app.js','/product-guide.js':'product-guide.js','/ui-config.js':'ui-config.js','/domain.css':'domain.css'}
DIAGNOSTIC_ROUTES=('/api/record',)
REQUIRES_CORE_API=1
