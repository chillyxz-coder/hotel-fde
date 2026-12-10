import json,hashlib,uuid
from datetime import datetime,timedelta
from sqlalchemy import select
from app.integration.models import Connector,EntityMap,Run,Fact
from app.integration.connectors import FIELDS,KEYS,validate,RestConnector,MySQLConnector
from app.store import encode, Session, uid
from app.integration.publication import overlay

def record_facts(s,batch,b):
    """Immutable typed revisions; legacy batch remains publication authority during migration."""
    kind=b['dataset']
    for row in b['rows']:
        key=encode([row[k] for k in KEYS[kind]])
        if s.scalar(select(Fact.id).where(Fact.tenant==batch.tenant,Fact.scope==batch.scope,Fact.batch_id==batch.id,Fact.business_key==key)) is None:
            s.add(Fact(tenant=batch.tenant,scope=batch.scope,batch_id=batch.id,dataset=kind,business_key=key,**row))

def mapping_config(dataset,mapping):
    if dataset not in FIELDS or not isinstance(mapping,dict): raise ValueError('invalid mapping')
    fields=FIELDS[dataset].split()
    if set(mapping)!=set(fields) or any(not isinstance(v,str) or not v or len(v)>128 for v in mapping.values()): raise ValueError('mapping must cover canonical fields')
    return mapping

def transform(dataset,rows,mapping,entities):
    result=[]
    for row in rows:
        if 'external_scope' in row and row['external_scope'] not in entities: raise ValueError('unmapped external scope')
        result.append({k:row.get(v) for k,v in mapping.items()})
    clean,errors=validate(dataset,result)
    if errors: raise ValueError('data quality rejected')
    return clean

def fetch(c):
    return (RestConnector() if c.source=='rest' else MySQLConnector()).fetch(c.dataset)

def serialize(c):
    return dict(id=str(uuid.UUID(bytes=c.id)),name=c.name,source=c.source,dataset=c.dataset,mapping=json.loads(c.mapping),mapping_version=c.mapping_version,checkpoint=c.checkpoint,interval_seconds=c.interval_seconds,enabled=c.enabled)

def run_sync(s,c,u,stage,raw=None,old_mapping=None,entities_override=None,version=None,archived=None):
    from app.integration.archive import archive
    mapping=old_mapping or json.loads(c.mapping)
    r=Run(tenant=c.tenant,scope=c.scope,connector_id=c.id,status='running',mapping_version=version or c.mapping_version,mapping_snapshot=encode(mapping),checkpoint_before=c.checkpoint)
    s.add(r); s.flush()
    try:
        rows=fetch(c) if raw is None else raw
        if len(rows)>100000: raise ValueError('row limit')
        data=encode(rows).encode(); r.digest=hashlib.sha256(data).hexdigest(); r.raw_key=archived if archived is not None else archive(c.tenant,c.scope,data)
        entities={m.external_id:m.internal_id for m in s.scalars(select(EntityMap).where(EntityMap.connector_id==c.id,EntityMap.tenant==c.tenant,EntityMap.scope==c.scope)) if m.internal_id==c.scope}
        entities=entities if entities_override is None else entities_override
        r.entity_snapshot=encode(entities)
        clean=transform(c.dataset,rows,mapping,entities)
        # Full source snapshot; only changed canonical rows are staged. Never infer deletions.
        from app.main import current
        previous={tuple(x[k] for k in KEYS[c.dataset]):x for x in current(s,u,c.scope)[c.dataset]}
        delta=[x for x in clean if previous.get(tuple(x[k] for k in KEYS[c.dataset]))!=x]
        if delta:
            digest=hashlib.sha256(encode(delta).encode()).hexdigest()
            b=stage(s,u,c.scope,c.dataset,delta,digest,r.raw_key); r.batch_id=b['id']; r.status='staged'
        else: r.status='unchanged'
        r.count=len(delta); r.checkpoint_after=r.digest
        # Checkpoint describes successful extraction, not publication; pending rows are rechecked next run.
        if old_mapping is None: c.checkpoint=r.digest
    except Exception as exc:
        r.status='failed'; r.error=type(exc).__name__
    c.next_run=datetime.utcnow()+timedelta(seconds=c.interval_seconds) if c.interval_seconds else None
    s.flush(); return run_view(r)

def run_view(r):
    return dict(id=str(uuid.UUID(bytes=r.id)),status=r.status,batch_id=r.batch_id,count=r.count,error=r.error,digest=r.digest,checkpoint_before=r.checkpoint_before,checkpoint_after=r.checkpoint_after,mapping_version=r.mapping_version)


def execute_sync(connector_id,u,stage, replay_id=None):
    """Claim in a short transaction; perform remote I/O outside database locks.
    A stale claimant cannot publish after another worker has acquired its lease.
    """
    from app.integration.archive import archive,restore
    from app.main import lock_scope
    from types import SimpleNamespace
    token=uid()
    with Session.begin() as s:
        c=s.scalar(select(Connector).where(Connector.id==connector_id,Connector.tenant==u['tenant'],Connector.scope==u['scope']).with_for_update())
        if c is None or not c.enabled: raise ValueError('connector unavailable')
        now=datetime.utcnow()
        if c.lease_until and c.lease_until>now: raise ValueError('sync busy')
        mapping=json.loads(c.mapping); version=c.mapping_version
        entities={m.external_id:m.internal_id for m in s.scalars(select(EntityMap).where(EntityMap.connector_id==c.id)) if m.internal_id==c.scope}
        old=None
        if replay_id:
            r=s.scalar(select(Run).where(Run.id==replay_id,Run.connector_id==c.id,Run.tenant==c.tenant,Run.scope==c.scope))
            if not r or not r.raw_key or r.entity_snapshot is None: raise ValueError('historical snapshot unavailable')
            mapping=json.loads(r.mapping_snapshot); entities=json.loads(r.entity_snapshot); version=r.mapping_version; old=(r.raw_key,r.digest)
        c.lease_token=token; c.lease_until=now+timedelta(minutes=5)
        config=SimpleNamespace(source=c.source,dataset=c.dataset,tenant=c.tenant,scope=c.scope)
    try:
        rows=json.loads(restore(config.tenant,config.scope,*old)) if old else fetch(config)
        if len(rows)>100000: raise ValueError('row limit')
        raw=encode(rows).encode(); key=archive(config.tenant,config.scope,raw)
        with Session.begin() as s:
            lock_scope(s,u,u['scope'])
            c=s.scalar(select(Connector).where(Connector.id==connector_id).with_for_update())
            if c.lease_token!=token or c.lease_until<=datetime.utcnow(): raise ValueError('lease expired')
            if not old and c.mapping_version!=version: raise ValueError('mapping changed')
            result=run_sync(s,c,u,stage,raw=rows,old_mapping=mapping,entities_override=entities,version=version,archived=key or '')
            if not old and result['status'] in ('staged','unchanged'): c.checkpoint=result['digest']
            return result
    finally:
        with Session.begin() as s:
            c=s.scalar(select(Connector).where(Connector.id==connector_id).with_for_update())
            if c and c.lease_token==token:
                c.lease_token=None; c.lease_until=None
                c.next_run=datetime.utcnow()+timedelta(seconds=c.interval_seconds) if c.interval_seconds else None

def published_facts(s,tenant,scope):
    """Read typed revisions; publication/revocation remains controlled by batch state."""
    from app.store import MODELS,body
    batches={b.id:body(b) for b in s.scalars(select(MODELS['batch']).where(MODELS['batch'].tenant==tenant,MODELS['batch'].scope==scope))}
    result={k:{} for k in KEYS}
    facts=list(s.scalars(select(Fact).where(Fact.tenant==tenant,Fact.scope==scope)))
    for f in sorted(facts,key=lambda f:batches.get(f.batch_id,{}).get('published',0)):
        if batches.get(f.batch_id,{}).get('status')!='confirmed': continue
        row={k:str(getattr(f,k)) for k in FIELDS[f.dataset].split()}
        clean,errors=validate(f.dataset,[row])
        if errors: raise ValueError('invalid persisted fact')
        row=clean[0]
        result[f.dataset][tuple(row[k] for k in KEYS[f.dataset])]=row
    from app.integration.publication import overlay
    return {k:list(v.values()) for k,v in overlay(s,tenant,scope,result).items()}
