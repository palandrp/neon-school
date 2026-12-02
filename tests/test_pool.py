# Domain and workbook adapter regression tests; use fictional records in temporary SQLite storage.
import tempfile,unittest,datetime as dt,csv, pathlib,sqlite3
from neon_operations import db,pool,etl
# Exercise domain validation, financial projections, import transactions, audit and backup without HTTP.
class PoolTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.original=(db.DATA,db.DB);db.DATA=pathlib.Path(self.tmp.name)/'data';db.DB=db.DATA/'neon-operations.sqlite3';db.init()
 def tearDown(self):db.DATA,db.DB=self.original;self.tmp.cleanup()
 def fixture(self,c):
  def put(t,d):return db.save(c,t,pool.validate(c,t,d),'test')[0]
  s=put('seasons',{'name':'Synthetic','start':'2026-01-01','end':'2026-04-30'});st=put('students',{'name':'Example Student','contact':'example only'});g=put('groups',{'season_id':s['id'],'code':'G1','weekday':0,'time':'16:00','price':10000,'capacity':1,'active':1});e=put('enrollments',{'student_id':st['id'],'group_id':g['id'],'start':'2026-01-06','end':'2026-03-02'});put('exceptions',{'season_id':s['id'],'group_id':None,'date':'2026-01-19'});p=put('payments',{'enrollment_id':e['id'],'date':'2026-01-02','modules':1,'lessons':5,'amount':10000,'method':'Cash','void':0});return s,st,g,e,p
 def test_coverage(self):
  with db.transaction(True) as c:
   s,st,g,e,p=self.fixture(c);x=pool.snapshot(c,asof='2026-03-03');v=x['coverage'][0];self.assertEqual(v['past'],7);self.assertEqual(v['debt_lessons'],5);self.assertEqual(v['debt_amount'],'10000');self.assertEqual(v['cells']['2026-01-19'],'cancelled');self.assertEqual(v['cells']['2026-01-05'],'outside');self.assertEqual(x['payment_coverage'][p['id']]['dates'],['2026-01-12','2026-01-26']);self.assertEqual((p['period_start'],p['period_end']),('2026-01-02','2026-02-01'));self.assertEqual(v['status'],'ended')
   instructor=pool.snapshot(c,'instructor');self.assertEqual(instructor['payments'],[]);self.assertNotIn('contact',instructor['students'][0]);self.assertNotIn('debt_amount',instructor['coverage'][0]);self.assertNotIn('price',instructor['groups'][0]);self.assertNotIn('paid',instructor['coverage'][0]['cells'].values())
 def test_audit_revision_backup(self):
  with db.transaction(True) as c:
   s,st,g,e,p=self.fixture(c);clean=pool.validate(c,'students',{'name':'Updated'},st);clean['id']=st['id'];new,changed=db.save(c,'students',clean,'test',st['rev']);self.assertTrue(changed);self.assertEqual(new['rev'],2)
   with self.assertRaises(ValueError):db.save(c,'students',clean,'test',1)
   self.assertEqual(c.execute("SELECT count(*) FROM audit WHERE entity='students'").fetchone()[0],2)
  path=db.backup();c=sqlite3.connect(path);self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');c.close()
 def test_backup_schema_and_offline_restore(self):
  from neon_operations import cli
  from unittest.mock import patch
  import sys
  with db.transaction(True) as c:
   _,st,_,_,_=self.fixture(c)
  backup=db.backup()
  with db.transaction(True) as c:
   db.save(c,'students',{'id':st['id'],'name':'Changed after backup'},'test',st['rev'])
  # A valid SQLite file carrying only the schema version must not replace the live ledger.
  fake=pathlib.Path(self.tmp.name)/'fake.sqlite3'
  with sqlite3.connect(fake) as c:c.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
  with patch.object(sys,'argv',['cli','restore',str(fake)]),self.assertRaisesRegex(ValueError,'schema does not match'):cli.main()
  with db.transaction() as c:self.assertEqual(db.get(c,'students',st['id'])['name'],'Changed after backup')
  with patch.object(sys,'argv',['cli','restore',str(backup)]):cli.main()
  with db.transaction() as c:
   self.assertEqual(db.get(c,'students',st['id'])['name'],st['name']);db.check_snapshot(c)
 def test_fresh_schema_and_season_status(self):
  db.init()
  with db.transaction(True) as c:
   self.fixture(c);self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],db.SCHEMA_VERSION)
   self.assertEqual(pool.snapshot(c,asof='2026-05-01')['coverage'][0]['status'],'ended')
 def test_resume_after_illness_and_gap_settlement(self):
  with db.transaction(True) as c:
   def put(t,d):return db.save(c,t,pool.validate(c,t,d),'test')[0]
   s=put('seasons',{'name':'Synthetic','start':'2026-10-01','end':'2027-02-28'});st=put('students',{'name':'Example Student'});g=put('groups',{'season_id':s['id'],'code':'G1','weekday':0,'time':'16:00','price':10000,'capacity':1,'active':1});e=put('enrollments',{'student_id':st['id'],'group_id':g['id'],'start':'2026-10-01'});
   common={'enrollment_id':e['id'],'modules':1,'amount':10000,'method':'Cash','void':0}
   p1=put('payments',dict(common,date='2026-10-01'));p2=put('payments',dict(common,date='2026-12-01'))
   x=pool.snapshot(c,asof='2026-12-15')['coverage'][0];self.assertEqual(x['debt_lessons'],5);self.assertEqual(x['debt_amount'],'10000');self.assertEqual(x['debt_periods'][0]['dates'],['2026-11-02','2026-11-09','2026-11-16','2026-11-23','2026-11-30']);self.assertEqual(x['cells']['2026-12-07'],'paid');self.assertEqual(p2['period_end'],'2026-12-31')
   with self.assertRaisesRegex(ValueError,'overlaps'):put('payments',dict(common,date='2026-12-15'))
   pause=put('pauses',dict(enrollment_id=e['id'],start='2026-11-01',end='2026-11-15',reason='Approved leave'));x=pool.snapshot(c,asof='2026-12-15')['coverage'][0];self.assertEqual(x['waived_dates'],['2026-11-02','2026-11-09']);self.assertEqual(x['debt_lessons'],3)
   p3=put('payments',dict(common,date='2026-12-15',coverage_mode='custom',period_start='2026-11-16',period_end='2026-11-30',amount=6000));self.assertEqual(pool.snapshot(c,asof='2026-12-15')['coverage'][0]['debt_lessons'],0)
   db.save(c,'payments',dict(pool.validate(c,'payments',{'void':1},p3),id=p3['id']),'test',p3['rev']);x=pool.snapshot(c,asof='2026-12-15')['coverage'][0];self.assertEqual(x['debt_lessons'],3);self.assertEqual(x['cells']['2026-12-07'],'paid');self.assertEqual(db.get(c,'payments',p2['id'])['period_start'],'2026-12-01')
 def test_month_end_and_leap_year(self):
  self.assertEqual(pool.monthly_end('2026-12-01',1),'2026-12-31');self.assertEqual(pool.monthly_end('2027-01-31',1),'2027-02-27');self.assertEqual(pool.monthly_end('2028-01-31',1),'2028-02-28');self.assertEqual(pool.monthly_end('2026-11-15',2),'2027-01-14')
  with self.assertRaises(ValueError):pool.monthly_end('2026-12-01',0)
 def test_invalid_reference_and_attendance(self):
  with db.transaction(True) as c:
   s,st,g,e,p=self.fixture(c)
   with self.assertRaises(ValueError):pool.validate(c,'attendance',{'enrollment_id':e['id'],'date':'2026-01-19','status':'present'})
   v=pool.validate(c,'attendance',{'enrollment_id':e['id'],'date':'2026-01-12','status':'present'});db.save(c,'attendance',v,'test');self.assertEqual(pool.snapshot(c)['coverage'][0]['attendance']['2026-01-12'],'present')
   with self.assertRaises(ValueError):pool.validate(c,'enrollments',{'student_id':'missing','group_id':g['id'],'start':'2026-01-01'})
 def test_etl_idempotent_and_atomic(self):
  path=pathlib.Path(self.tmp.name);fixtures={'groups':[['Код группы','День недели','Время','Уровень','Классы','Цена модуля, AMD','Мест всего','Активна'],['G1','Понедельник','16:00','Level','1','10000','4','Да']],'students':[['ID','ФИО','Класс','Родитель','Контакт','Комментарий'],['U001','Example Student','1','','','']],'enrollments':[['Ученик','Группа','Дата начала','Дата окончания'],['Example Student','G1','2026-01-01','']],'calendar':[['Первый учебный день:','2026-01-01'],['Последний учебный день:','2026-06-30'],['Дата','Группа (пусто = все)','Причина'],['2026-01-05','','Holiday']],'payments':[['№','Дата оплаты','Ученик','Группа','Модулей','Сумма, AMD','Способ','Занятий'],['1','2026-01-01','Example Student','G1','1','','Cash','7']]}
  for name,rs in fixtures.items():
   with (path/(name+'.csv')).open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(rs)
  etl.import_folder(path)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'students')),0)
  etl.import_folder(path,apply=True);result=etl.import_folder(path,apply=True);self.assertEqual(result['summary']['payments_unchanged'],1);self.assertEqual(result['warnings']['explicit_lesson_override'],1)
  # A local note survives identical imports, unrelated source changes merge,
  # and overlapping changes fail without partial writes.
  with db.transaction(True) as c:
   st=db.rows(c,'students')[0];db.save(c,'students',{'id':st['id'],'notes':'Local note'},'test',st['rev']);g=db.rows(c,'groups')[0];db.save(c,'groups',{'id':g['id'],'price':15000},'test',g['rev'])
  etl.import_folder(path,apply=True)
  with db.transaction() as c:self.assertEqual(db.rows(c,'payments')[0]['amount'],10000);self.assertEqual(db.rows(c,'groups')[0]['price'],15000)
  fixtures['students'][1][2]='2'
  with (path/'students.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['students'])
  etl.import_folder(path,apply=True)
  with db.transaction() as c:st=db.rows(c,'students')[0];self.assertEqual((st['notes'],st['class_name']),('Local note','2'))
  fixtures['students'][1][5]='CSV note'
  with (path/'students.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['students'])
  with self.assertRaisesRegex(ValueError,'Conflicting local and CSV'):etl.import_folder(path,apply=True)
  fixtures['students'][1][5]=''
  with (path/'students.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['students'])
  with db.transaction(True) as c:
   x=db.rows(c,'exceptions')[0];db.delete(c,'exceptions',x['id'],'test',x['rev'])
  etl.import_folder(path,apply=True)
  with db.transaction() as c:self.assertEqual(db.rows(c,'exceptions'),[])
  # A matching app-owned payment must not be imported a second time.
  with db.transaction(True) as c:
   e=db.rows(c,'enrollments')[0];manual=db.save(c,'payments',pool.validate(c,'payments',{'enrollment_id':e['id'],'date':'2026-04-01','modules':1,'lessons':5,'amount':10000,'method':'Cash','void':0}),'test')[0]
  with (path/'payments.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['payments']+[['2','2026-04-01','Example Student','G1','1','10000','Cash','5']])
  with self.assertRaisesRegex(ValueError,'matches an app-entered payment'):etl.import_folder(path,apply=True)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'payments')),2)
  with (path/'payments.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['payments'][:1])
  with self.assertRaises(ValueError):etl.import_folder(path,apply=True)
  with db.transaction() as c:self.assertEqual(len(db.rows(c,'payments')),2);self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
  with (path/'payments.csv').open('w',newline='',encoding='utf8') as f:csv.writer(f).writerows(fixtures['payments']+[['2','2026-05-01','Example Student','G1','1','10000','Cash','5']])
  result=etl.import_folder(path,apply=True);self.assertEqual(result['warnings']['new_csv_monthly_periods'],1)
  with db.transaction() as c:
   ps=db.rows(c,'payments');legacy=next(p for p in ps if p['coverage_mode']=='legacy');monthly=next(p for p in ps if p['date']=='2026-05-01');self.assertEqual((monthly['period_start'],monthly['period_end']),('2026-05-01','2026-05-31'));self.assertEqual((legacy['period_start'],legacy['period_end']),('2026-01-12','2026-02-23'))
  result=etl.import_folder(path,apply=True);self.assertEqual(result['summary']['payments_unchanged'],2)

if __name__=='__main__':unittest.main()
