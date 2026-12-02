#!/usr/bin/env python3
"""Export the five original input pages, using Excel's saved values, offline."""
import argparse,csv,os,re,zipfile,xml.etree.ElementTree as ET
from pathlib import Path,PurePosixPath

SHEETS={'01_Группы','02_Ученики','03_Распределение','04_Календарь','05_Платежи'}
M={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

# Trusted offline exporter: resolve expected worksheets (including hidden ones), preserve positions and cached values.
def export(source,out):
 os.umask(0o077);out=Path(out);out.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(source) as z:
  wb=ET.fromstring(z.read('xl/workbook.xml'));rels={r.get('Id'):r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))};shared=[]
  if 'xl/sharedStrings.xml' in z.namelist():shared=[''.join(t.text or '' for t in s.findall('.//m:t',M)) for s in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',M)]
  sheets={s.get('name'):s.get(R+'id') for s in wb.findall('m:sheets/m:sheet',M)}
  if not SHEETS<=sheets.keys():raise ValueError('Workbook does not contain all five expected input sheets.')
  for name in sorted(SHEETS):
   target=rels[sheets[name]];path=target.lstrip('/') if target.startswith('/') else str(PurePosixPath('xl')/target)
   doc=ET.fromstring(z.read(path));dest=out/(name+'.csv');tmp=dest.with_suffix('.tmp')
   with tmp.open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);last=0
    for row in doc.findall('m:sheetData/m:row',M):
     num=int(row.get('r'));vals=[]
     for _ in range(last+1,num):w.writerow([])
     last=num
     for c in row.findall('m:c',M):
      col=0
      for ch in re.match('[A-Z]+',c.get('r')).group():col=col*26+ord(ch)-64
      v=c.find('m:v',M);val=(v.text or '') if v is not None else '';typ=c.get('t')
      if typ=='s' and val:val=shared[int(val)]
      elif typ=='inlineStr':val=''.join(t.text or '' for t in c.findall('.//m:t',M))
      vals.extend(['']*max(0,col-len(vals)));vals[col-1]=val
     w.writerow(vals)
   # Publish each private CSV atomically after writing it; the batch itself is not a transaction.
   tmp.chmod(0o600);tmp.replace(dest)
 print('Exported five private CSV pages. Source values were not printed.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('workbook');p.add_argument('destination');a=p.parse_args();export(a.workbook,a.destination)
