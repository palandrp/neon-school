"""Workbook-specific CSV adapter. No private input is bundled."""
import csv, hashlib, json, re, datetime as dt
from collections import Counter, defaultdict
from pathlib import Path
from decimal import Decimal
from . import db,pool
# The five linked sheets form one workbook-level contract; aliases change filenames, not column semantics.
NAMES={'groups':('01_Группы','groups'),'students':('02_Ученики','students'),'enrollments':('03_Распределение','enrollments'),'calendar':('04_Календарь','calendar'),'payments':('05_Платежи','payments')}
# Exact source header prefixes (including source language) used to identify the correct CSV layout.
HEADERS={'groups':('Код группы','День недели','Время','Уровень','Классы','Цена модуля, AMD','Мест всего','Активна'),'students':('ID','ФИО','Класс','Родитель','Контакт','Комментарий'),'enrollments':('Ученик','Группа','Дата начала','Дата окончания'),'calendar':('Дата','Группа (пусто = все)','Причина'),'payments':('№','Дата оплаты','Ученик','Группа','Модулей','Сумма, AMD','Способ','Занятий')}
DAYS=['понедельник','вторник','среда','четверг','пятница','суббота','воскресенье']
# Read one alias per sheet, detect a unique delimiter/header match and reject ambiguous inputs.
def read(path,key):
 candidates=[path/(n+'.csv') for n in NAMES[key]];found=[p for p in candidates if p.is_file()]
 if len(found)!=1:raise ValueError('Expected exactly one CSV for '+key)
 if found[0].stat().st_size>32*1024*1024:raise ValueError('CSV exceeds size limit: '+key)
 text=found[0].read_bytes().decode('utf-8-sig');matches=[];header=HEADERS[key]
 for delim in (';',',','\t'):
  try:rs=[[x.strip() for x in r] for r in csv.reader(text.splitlines(keepends=True),delimiter=delim,strict=True)]
  except csv.Error:continue
  if sum(tuple(r[:len(header)])==header for r in rs)==1:matches.append(rs)
 if len(matches)!=1:raise ValueError('Missing, duplicated or incompatible CSV header: '+key)
 return matches[0]
# Treat omitted trailing CSV cells as empty strings.
def cell(r,i):return r[i] if i<len(r) else ''
# Locate a known first-column label after optional workbook title rows.
def locate(rs,label):
 for i,r in enumerate(rs):
  if cell(r,0).casefold()==label.casefold():return i
 raise ValueError('Missing header: '+label)
# Normalize supported text dates and whole Excel serials from the 1900 date system.
def dat(v):
 if not v:return ''
 for f in ('%Y-%m-%d','%d.%m.%Y','%d/%m/%Y','%Y/%m/%d'):
  try:return dt.datetime.strptime(v,f).date().isoformat()
  except ValueError:pass
 try:
  serial=Decimal(v.replace(',','.'));n=int(serial)
  if serial!=n or n<61:raise ValueError()
  return (dt.date(1899,12,30)+dt.timedelta(days=n)).isoformat()
 except Exception:raise ValueError('Invalid date format') from None
# Normalize local times or Excel fractional-day values to HH:MM.
def tm(v):
 try:return dt.time.fromisoformat(v).strftime('%H:%M')
 except ValueError:pass
 try:
  mins=round(float(v.replace(',','.'))*1440);return f'{mins//60:02d}:{mins%60:02d}'
 except ValueError:raise ValueError('Invalid time format') from None
# Parse whole values without floating-point rounding; accept decimal comma and grouping spaces.
def integer(v):
 d=Decimal(v.replace(' ','').replace('\u00a0','').replace(',','.'));n=int(d)
 if n!=d:raise ValueError('Expected whole number')
 return n
# Validate a complete linked batch in one write transaction; preview rolls back, apply persists and records the summary.
def import_folder(path,actor='etl',apply=False,guard=None,expected_revision=None,backup=False):
 path=Path(path);raw={k:read(path,k) for k in NAMES};summary=Counter();warnings=Counter();seen={k:set() for k in NAMES};db.init()
 with db.transaction(True) as c:
  if guard:guard(c)
  # Bind preview to audit high-water mark, import count and business date; check under the writer lock.
  revision=[c.execute("SELECT coalesce(max(id),0) FROM audit").fetchone()[0],c.execute("SELECT count(*) FROM imports").fetchone()[0],db.today()]
  if expected_revision is not None and revision!=expected_revision:raise ValueError("Workspace changed since preview. Validate the batch again.")
  if apply and backup:db.backup()
  # Look up the last normalized source state and stable application record ID.
  def baseline(t,key):
   return c.execute('SELECT record_id,source_json FROM etl_baseline WHERE entity=? AND source_key=?',(t,key)).fetchone()
  # Resolve source identity, merge source/local fields against the baseline, validate, save and update the baseline.
  def put(t,d,i=None,key=None):
   previous=baseline(t,key) if key is not None else None
   if previous:i=previous['record_id']
   old=db.get(c,t,i) if i else None;clean=pool.validate(c,t,d,None if previous else old)
   for k in ('source_id','source_key','position'):
    if k in d:clean[k]=d[k]
   source=dict(clean)
   if key is not None:
    if previous:
     last=json.loads(previous['source_json'])
     if not old:
      if t=='exceptions' and source==last:
       summary['exceptions_locally_deleted']+=1;return None
      raise ValueError('Source record conflicts with a local deletion: '+t)
     # Three-way merge: retain local-only edits, accept source-only edits, reject divergent edits to the same field.
     merged={}
     for field,value in source.items():
      prior=last.get(field);local=old.get(field)
      if local!=prior and value!=prior and local!=value:raise ValueError('Conflicting local and CSV changes: '+t+'/'+field)
      merged[field]=local if value==prior else value
     clean=pool.validate(c,t,merged,old)
     if 'source_id' in merged:clean['source_id']=merged['source_id']
    elif old:
     if c.execute('SELECT 1 FROM etl_baseline WHERE entity=? AND record_id=?',(t,old['id'])).fetchone():raise ValueError('Source identity changed: '+t)
     if any(old.get(k)!=v for k,v in source.items()):raise ValueError('Existing record differs from CSV; reconcile before establishing import baseline: '+t)
   if i:clean['id']=i
   row,changed=db.save(c,t,clean,actor);summary[t+('_changed' if changed else '_unchanged')]+=1
   if key is not None:c.execute('INSERT INTO etl_baseline VALUES(?,?,?,?) ON CONFLICT(entity,source_key) DO UPDATE SET source_json=excluded.source_json',(t,key,row['id'],json.dumps(source,ensure_ascii=False,sort_keys=True)))
   return row
  # Season identity comes from the first teaching day; build dependent maps in foreign-key order.
  cal=raw['calendar'];start=dat(cell(cal[locate(cal,'Первый учебный день:')],1));end=dat(cell(cal[locate(cal,'Последний учебный день:')],1));sid='season-'+start;initial_batch=baseline('seasons',sid) is None;put('seasons',{'name':start[:4]+'–'+end[:4],'start':start,'end':end},sid,key=sid)
  groupmap={};source_prices={};studentmap={};enrollmap={};source_groups={};source_enrollments={};source_exceptions=[]
  for r in raw['groups'][locate(raw['groups'],'Код группы')+1:]:
   code=cell(r,0)
   if not code:
    if any(cell(r,i) for i in range(1,8)):raise ValueError('Group row missing identity')
    continue
   if code in groupmap:raise ValueError('Duplicate group code')
   g=c.execute('SELECT id FROM groups WHERE season_id=? AND code=?',(sid,code)).fetchone();active=cell(r,7).casefold();source_prices[code]=integer(cell(r,5))
   if active not in ('да','нет','yes','no','1','0'):raise ValueError('Invalid group active flag')
   groupmap[code]=put('groups',dict(season_id=sid,code=code,weekday=DAYS.index(cell(r,1).casefold()),time=tm(cell(r,2)),level=cell(r,3),classes=cell(r,4),price=integer(cell(r,5)),capacity=integer(cell(r,6)),active=int(active in ('да','yes','1'))),g[0] if g else None,key=json.dumps([sid,code]))['id']
   source_groups[code]={'id':groupmap[code],'weekday':DAYS.index(cell(r,1).casefold())}
  # Source IDs and names must resolve unambiguously; workbook IDs may be row-dependent.
  for r in raw['students'][locate(raw['students'],'ID')+1:]:
   name=cell(r,1);source=cell(r,0)
   if not name:
    if any(cell(r,i) for i in range(2,6)):raise ValueError('Student row missing name')
    continue
   if name in studentmap or not source or source in seen['students']:raise ValueError('Duplicate/missing student identity')
   seen['students'].add(source);existing=c.execute('SELECT * FROM students WHERE source_id=?',(source,)).fetchone()
   prior=baseline('students',source)
   if prior and json.loads(prior['source_json'])['name']!=name:raise ValueError('Student source ID/name conflict: spreadsheet IDs are row-dependent; reconcile before importing.')
   if existing and not prior and existing['name']!=name:raise ValueError('Student ID/name conflict: reconcile before importing.')
   if not existing:
    matches=c.execute('SELECT * FROM students WHERE name=?',(name,)).fetchall()
    if matches:raise ValueError('Student name already exists with a different identity; reconcile before importing.')
   studentmap[name]=put('students',dict(source_id=source,name=name,class_name=cell(r,2),parent=cell(r,3),contact=cell(r,4),notes=cell(r,5)),existing['id'] if existing else None,key=source)['id']
  # Resolve name and group code to internal IDs before importing any dependent payments.
  for r in raw['enrollments'][locate(raw['enrollments'],'Ученик')+1:]:
   name,code=cell(r,0),cell(r,1)
   if not name and not code:
    if any(cell(r,i) for i in (2,3)):raise ValueError('Enrollment row missing identity')
    continue
   if (name,code) in enrollmap or name not in studentmap or code not in groupmap:raise ValueError('Duplicate or unresolved enrollment')
   s,g=studentmap[name],groupmap[code];existing=c.execute('SELECT id FROM enrollments WHERE student_id=? AND group_id=?',(s,g)).fetchone()
   enrollmap[name,code]=put('enrollments',dict(student_id=s,group_id=g,start=dat(cell(r,2)),end=dat(cell(r,3))),existing[0] if existing else None,key=json.dumps([sid,s,g]))['id']
   source_enrollments[name,code]=dat(cell(r,2))
  for r in cal[locate(cal,'Дата')+1:]:
   if not cell(r,0):
    if any(cell(r,i) for i in (1,2)):raise ValueError('Calendar exception missing date')
    continue
   d=dat(cell(r,0));code=cell(r,1)
   if code and code not in groupmap:raise ValueError('Unknown exception group')
   g=groupmap.get(code);key=(d,g)
   if key in seen['calendar']:raise ValueError('Duplicate calendar exception')
   seen['calendar'].add(key);existing=c.execute('SELECT id FROM exceptions WHERE season_id=? AND group_id IS ? AND date=?',(sid,g,d)).fetchone()
   put('exceptions',dict(season_id=sid,group_id=g,date=d,reason=cell(r,2)),existing[0] if existing else None,key=json.dumps([sid,g,d]))
   source_exceptions.append({'season_id':sid,'group_id':g,'date':d})
  # Use source schedule/tariff, not local edits, to reconstruct historical coverage and source payment identity.
  source_schedules={code:pool.schedule(g,{'id':sid,'start':start,'end':end},source_exceptions)[1] for code,g in source_groups.items()}
  # Identical source receipts are disambiguated by occurrence count; the workbook lacks stable payment IDs.
  occurrence=Counter();incoming=set();position=0;order_by_enrollment={};legacy_credits=Counter()
  for r in raw['payments'][locate(raw['payments'],'№')+1:]:
   name,code=cell(r,2),cell(r,3)
   if not name and not code:
    if any(cell(r,i) for i in (1,4,5,6,7,11)):raise ValueError('Payment row missing identity')
    continue
   if (name,code) not in enrollmap:raise ValueError('Unresolved payment enrollment')
   lesson=integer(cell(r,7)) if cell(r,7) else integer(cell(r,4))*5
   if not cell(r,4):
    if lesson%5:raise ValueError('Missing modules with non-multiple-of-five lessons')
    warnings['modules_inferred_from_lessons']+=1
   mod=integer(cell(r,4)) if cell(r,4) else lesson//5
   if lesson!=mod*5:warnings['explicit_lesson_override']+=1
   amount=integer(cell(r,5)) if cell(r,5) else mod*source_prices[code];position+=1
   d=dict(enrollment_id=enrollmap[name,code],date=dat(cell(r,1)),modules=mod,lessons=lesson,amount=amount,method=cell(r,6),notes=cell(r,11),void=0)
   # Hash normalized source receipt fields and season; a changed source row is not silently treated as a correction.
   base=hashlib.sha256(json.dumps([sid,d],sort_keys=True,ensure_ascii=False).encode()).hexdigest();occurrence[base]+=1;key=sid+':'+base+':'+str(occurrence[base]);incoming.add(key)
   # Reconstruct the historical credit allocation in source order only when cached bounds are unavailable.
   historical_dates=[v for v in source_schedules[code] if v>=source_enrollments[name,code]];offset=legacy_credits[name,code];allocated=historical_dates[offset:offset+lesson];legacy_credits[name,code]+=lesson
   existing=c.execute('SELECT * FROM payments WHERE source_key=?',(key,)).fetchone()
   # Read cached historical dates only for initial or previously imported legacy records.
   cached_start,cached_end=(dat(cell(r,8)),dat(cell(r,9))) if initial_batch or (existing and existing['coverage_mode']=='legacy') else ('','')
   if bool(cached_start)!=bool(cached_end):warnings['legacy_partial_cached_coverage']+=1
   if cached_start and cached_end:
    if cached_end<cached_start:raise ValueError('Invalid cached payment coverage period')
    period_start,period_end=cached_start,cached_end
    if [v for v in historical_dates if cached_start<=v<=cached_end]!=allocated:warnings['legacy_cached_coverage_differs_from_credit_order']+=1
   elif initial_batch or (existing and existing['coverage_mode']=='legacy'):
    warnings['legacy_coverage_reconstructed']+=1
    period_start=allocated[0] if allocated else '';period_end=allocated[-1] if allocated else ''
   else:period_start=period_end=''
   if (initial_batch or (existing and existing['coverage_mode']=='legacy')) and not period_start:warnings['legacy_no_coverage_in_season']+=1
   if existing:
    summary['payments_unchanged']+=1
    if existing['coverage_mode']=='legacy' and (existing['period_start'],existing['period_end'])!=(period_start,period_end):warnings['legacy_coverage_retained_review_if_needed']+=1
    if existing['position']<order_by_enrollment.get(d['enrollment_id'],0):raise ValueError('Existing payment rows reordered within an enrollment; import blocked.')
    order_by_enrollment[d['enrollment_id']]=existing['position']
   else:
    # A payment entered manually and then added to the old workbook cannot be
    # identified safely without an upstream transaction ID. Fail closed.
    if c.execute('SELECT 1 FROM payments WHERE source_key IS NULL AND enrollment_id=? AND date=? AND amount=?',(d['enrollment_id'],d['date'],d['amount'])).fetchone():raise ValueError('New CSV payment matches an app-entered payment; reconcile before importing to prevent double counting.')
    if initial_batch:
     payment=dict(d,source_key=key,coverage_mode='legacy',period_start=period_start,period_end=period_end)
    else:
     if lesson!=mod*5:raise ValueError('New CSV payment has a custom lesson-credit count. Record or reconcile its exact coverage period in the app instead.')
     payment=dict(d,source_key=key,coverage_mode='monthly',period_start=d['date'],period_end=pool.monthly_end(d['date'],mod));warnings['new_csv_monthly_periods']+=1
    created=put('payments',payment);order_by_enrollment[d['enrollment_id']]=created['position']
  # Missing or modified historical payment identities require reconciliation; absence is not an instruction to delete.
  oldkeys={r[0] for r in c.execute('SELECT source_key FROM payments WHERE source_key LIKE ?',(sid+':%',))}
  if oldkeys-incoming:raise ValueError('CSV payment rows removed or changed: import blocked to prevent double counting. Use the app to correct/void payments; preserve original source rows.')
  # Check domain-wide consistency before committing or rolling back the preview.
  pool.check_attendance(c);pool.check_payment_coverage(c)
  warnings['retained_groups_missing_from_csv']=sum(r['id'] not in groupmap.values() for r in c.execute('SELECT id FROM groups WHERE season_id=?',(sid,)));warnings['retained_enrollments_missing_from_csv']=sum(r['id'] not in enrollmap.values() for r in c.execute('SELECT e.id FROM enrollments e JOIN groups g ON e.group_id=g.id WHERE g.season_id=?',(sid,)));warnings['retained_exceptions_missing_from_csv']=sum((r['date'],r['group_id']) not in seen['calendar'] for r in c.execute('SELECT date,group_id FROM exceptions WHERE season_id=?',(sid,)));warnings['retained_students_missing_from_csv']=sum(r['source_id'] not in seen['students'] for r in c.execute('SELECT source_id FROM students WHERE source_id IS NOT NULL'));snapshot=pool.snapshot(c);warnings['over_capacity_groups']=sum(g['free']<0 for g in snapshot['groups']);warnings['exceptions_outside_weekday']=sum(bool(x['group_id']) and x['date'] not in snapshot['schedules'][x['group_id']]['dates'] for x in snapshot['exceptions']);warnings['payments_without_eligible_dates']=sum(not v['dates'] for v in snapshot['payment_coverage'].values());warnings['overlapping_payment_periods']=sum(v['overlap'] for v in snapshot['payment_coverage'].values());result={'summary':dict(summary),'warnings':dict(warnings),'applied':apply,'revision':revision}
  if apply:c.execute('INSERT INTO imports VALUES(?,?,?,?)',(db.uid(),db.now(),actor,json.dumps(result)))
  else:c.rollback()
 return result
