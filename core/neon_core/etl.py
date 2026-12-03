"""Reusable transactional ETL primitives for linked input adapters."""
import json
from contextlib import contextmanager
from collections import Counter
from . import db

@contextmanager
def import_transaction(actor,apply,guard=None,expected_revision=None,backup=False):
    """Serialize the batch, check preview revision, back up before writes and roll back previews."""
    db.init()
    with db.transaction(True) as c:
        if guard:guard(c)
        revision=[c.execute('SELECT coalesce(max(id),0) FROM audit').fetchone()[0],c.execute('SELECT count(*) FROM imports').fetchone()[0],db.today()]
        if expected_revision is not None and revision!=expected_revision:raise ValueError('Workspace changed since preview. Validate the batch again.')
        if apply and backup:db.backup()
        result={}
        yield c,revision,result
        if not result:raise RuntimeError('ETL adapter did not produce a result.')
        if apply:c.execute('INSERT INTO imports VALUES(?,?,?,?)',(db.uid(),db.now(),actor,json.dumps(result)))
        else:c.rollback()

class Reconciler:
    """Three-way merge against the last accepted normalized source, not a database overwrite."""
    def __init__(self,c,actor,validate,summary=None,source_fields=(),merge_fields=(),preserve_deleted=()):
        self.c=c;self.actor=actor;self.validate=validate;self.summary=summary if summary is not None else Counter()
        self.source_fields=tuple(source_fields);self.merge_fields=tuple(merge_fields);self.preserve_deleted=frozenset(preserve_deleted)

    def baseline(self,table,key):
        return self.c.execute('SELECT record_id,source_json FROM etl_baseline WHERE entity=? AND source_key=?',(table,key)).fetchone()

    def put(self,t,d,i=None,key=None):
        c=self.c;summary=self.summary
        previous=self.baseline(t,key) if key is not None else None
        if previous:i=previous['record_id']
        old=db.get(c,t,i) if i else None;clean=self.validate(c,t,d,None if previous else old)
        for k in self.source_fields:
            if k in d:clean[k]=d[k]
        source=dict(clean)
        if key is not None:
            if previous:
                last=json.loads(previous['source_json'])
                if not old:
                    if t in self.preserve_deleted and source==last:
                        summary[t+'_locally_deleted']+=1;return None
                    raise ValueError('Source record conflicts with a local deletion: '+t)
                merged={}
                for field,value in source.items():
                    prior=last.get(field);local=old.get(field)
                    if local!=prior and value!=prior and local!=value:raise ValueError('Conflicting local and CSV changes: '+t+'/'+field)
                    merged[field]=local if value==prior else value
                clean=self.validate(c,t,merged,old)
                for field in self.merge_fields:
                    if field in merged:clean[field]=merged[field]
            elif old:
                if c.execute('SELECT 1 FROM etl_baseline WHERE entity=? AND record_id=?',(t,old['id'])).fetchone():raise ValueError('Source identity changed: '+t)
                if any(old.get(k)!=v for k,v in source.items()):raise ValueError('Existing record differs from CSV; reconcile before establishing import baseline: '+t)
        if i:clean['id']=i
        row,changed=db.save(c,t,clean,self.actor);summary[t+('_changed' if changed else '_unchanged')]+=1
        if key is not None:c.execute('INSERT INTO etl_baseline VALUES(?,?,?,?) ON CONFLICT(entity,source_key) DO UPDATE SET source_json=excluded.source_json',(t,key,row['id'],json.dumps(source,ensure_ascii=False,sort_keys=True)))
        return row
