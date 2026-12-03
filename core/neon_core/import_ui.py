"""Bounded browser upload, using the same linked-sheet ETL as the CLI."""
import base64, binascii, hashlib, hmac, json, secrets, tempfile, time, zipfile, csv, re
from pathlib import Path
from xml.etree import ElementTree as ET
from .config import PRODUCT, etl as get_etl
# The configured adapter is trusted application code.
etl=get_etl()
# Limit decoded payload and JSON/base64 envelope separately; previews expire on process restart.
MAX_BYTES=8*1024*1024
MAX_BODY=12*1024*1024
KEY=secrets.token_bytes(32)
M={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

# Workbook conversion does not run formulas, macros or external links.
# Read only the expected OOXML parts and cached values. Output CSVs to a caller-owned temporary directory.
def workbook(source,out):
    with zipfile.ZipFile(source) as z:
        infos=z.infolist()
        if len(infos)>500 or sum(i.file_size for i in infos)>64*1024*1024 or len({i.filename for i in infos})!=len(infos):raise ValueError('Workbook expansion limit exceeded or duplicate ZIP entries.')
        # Bound each XML part and reject entity/DTD declarations before parsing.
        def xml(name):
            info=z.getinfo(name)
            if info.file_size>16*1024*1024:raise ValueError('Workbook XML part exceeds limit.')
            raw=z.read(info)
            # OOXML files are UTF-8 or UTF-16; reject DTD/entity declarations in either.
            if re.search(br'<!\s*(DOCTYPE|ENTITY)',raw.replace(b'\x00',b''),re.I):raise ValueError('Workbook XML declarations are not supported.')
            return ET.fromstring(raw)
        wb=xml('xl/workbook.xml');rels={r.get('Id'):r.get('Target') for r in xml('xl/_rels/workbook.xml.rels') if r.get('TargetMode')!='External'}
        if wb.find('m:workbookPr',M) is not None and wb.find('m:workbookPr',M).get('date1904') in ('1','true'):raise ValueError('1904 workbook date system is not supported. Export CSV dates as text.')
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():shared=[''.join(t.text or '' for t in s.findall('.//m:t',M)) for s in xml('xl/sharedStrings.xml').findall('m:si',M)]
        # Use workbook relationships rather than assuming worksheet numbering or visibility.
        sheets={s.get('name'):s.get(R+'id') for s in wb.findall('m:sheets/m:sheet',M)}
        names={v[0] for v in etl.NAMES.values()}
        if not names<=sheets.keys():raise ValueError('Workbook must contain all required input sheets, including hidden sheets.')
        total=0
        for name in sorted(names):
            target=rels[sheets[name]];path=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            if not re.fullmatch(r'xl/worksheets/[^/]+\.xml',path):raise ValueError('Unexpected workbook worksheet location.')
            doc=xml(path);dest=out/(name+'.csv')
            with dest.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f);last=0
                # Preserve physical row and column positions, including blank rows/cells needed by the adapter.
                for row in doc.findall('m:sheetData/m:row',M):
                    num=int(row.get('r'))
                    if not last<num<=20000:raise ValueError('Worksheet row limit exceeded or rows out of order.')
                    for _ in range(last+1,num):w.writerow([])
                    last=num;vals=[]
                    for c in row.findall('m:c',M):
                        m=re.fullmatch(r'([A-Z]{1,3})[0-9]+',c.get('r',''))
                        if not m:raise ValueError('Invalid workbook cell reference.')
                        col=0
                        for ch in m.group(1):col=col*26+ord(ch)-64
                        if not 1<=col<=256:raise ValueError('Worksheet column limit exceeded.')
                        v=c.find('m:v',M);val=(v.text or '') if v is not None else '';typ=c.get('t')
                        if typ=='s' and val:val=shared[int(val)]
                        elif typ=='inlineStr':val=''.join(t.text or '' for t in c.findall('.//m:t',M))
                        vals.extend(['']*max(0,col-len(vals)));vals[col-1]=val
                    w.writerow(vals)
                    if f.tell()+total>MAX_BYTES:raise ValueError('Expanded CSV batch exceeds 8 MiB.')
            total+=dest.stat().st_size
            if total>MAX_BYTES:raise ValueError('Expanded CSV batch exceeds 8 MiB.')

# Accept one workbook or exactly five named CSVs, decode with strict limits and fingerprint the canonical batch.
def prepare(files,out):
    if not isinstance(files,list) or len(files) not in (1,len(etl.NAMES)):raise ValueError('Choose one XLSX workbook or all required linked CSV sheets.')
    allowed={n+'.csv':k for k,names in etl.NAMES.items() for n in names};seen=set();total=0;fingerprint=hashlib.sha256();decoded=[]
    for item in files:
        if not isinstance(item,dict) or set(item)!={'name','data'} or not isinstance(item['name'],str) or not isinstance(item['data'],str):raise ValueError('Invalid file upload.')
        name=item['name'];kind='workbook' if len(files)==1 and name.lower().endswith('.xlsx') else allowed.get(name)
        if not kind or kind in seen:raise ValueError('Missing, duplicate or unexpected input sheet. Use the names shown in the import guide.')
        seen.add(kind)
        try:raw=base64.b64decode(item['data'],validate=True)
        except (ValueError,binascii.Error):raise ValueError('Invalid file encoding.') from None
        total+=len(raw)
        if not raw or total>MAX_BYTES:raise ValueError('Files must be nonempty; combined upload limit is 8 MiB.')
        decoded.append((kind,raw))
    for kind,raw in sorted(decoded):
        fingerprint.update(kind.encode()+b'\0'+hashlib.sha256(raw).digest())
        if kind=='workbook':
            path=out/'source.xlsx';path.write_bytes(raw)
            try:workbook(path,out)
            except (zipfile.BadZipFile,ET.ParseError,KeyError,IndexError,TypeError,RuntimeError):raise ValueError('Invalid XLSX structure. Save the workbook in Excel and try again, or upload the required CSV sheets.') from None
            finally:path.unlink(missing_ok=True)
        else:(out/(kind+'.csv')).write_bytes(raw)
    return fingerprint.hexdigest()

# Sign user, file fingerprint, workspace revision and expiry with an in-memory HMAC key.
def issue(user,fingerprint,revision):
    payload=json.dumps([user,fingerprint,revision,int(time.time())+900],separators=(',',':')).encode();return base64.urlsafe_b64encode(payload).decode()+'.'+hmac.new(KEY,payload,hashlib.sha256).hexdigest()

# Reject stale, modified or cross-user tokens; return the revision for the transactional ETL check.
def verify(token,user,fingerprint):
    try:
        if not isinstance(token,str) or len(token)>2048:raise ValueError()
        body,signature=token.split('.');raw=base64.urlsafe_b64decode(body);u,f,revision,expires=json.loads(raw)
        if not hmac.compare_digest(signature,hmac.new(KEY,raw,hashlib.sha256).hexdigest()) or u!=user or f!=fingerprint or expires<time.time():raise ValueError()
        return revision
    except (ValueError,TypeError,binascii.Error):raise ValueError('Preview expired or files changed. Validate the batch again.') from None

# Use ephemeral files for both phases; the same adapter handles browser and CLI imports.
def run(files,user,guard,token=None):
    with tempfile.TemporaryDirectory(prefix=PRODUCT.SLUG+'-import-') as folder:
        path=Path(folder);fingerprint=prepare(files,path)
        revision=verify(token,user,fingerprint) if token is not None else None
        result=etl.import_folder(path,actor=user,apply=token is not None,guard=guard,expected_revision=revision,backup=token is not None)
        if token is None:result['preview_token']=issue(user,fingerprint,result['revision'])
        result.pop('revision',None)
        return result
