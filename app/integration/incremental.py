"""通用增量协议：源端单调序号、不可变事件、独立发布游标。"""
import json, hashlib, uuid
from sqlalchemy import Column, String, Integer, Text, BINARY, ForeignKeyConstraint, UniqueConstraint, select
from app.store import Base, encode, Session
from app.integration.models import Scoped, Connector

class Stream(Scoped, Base):
    __tablename__='incremental_streams'
    name=Column(String(100),nullable=False)
    source=Column(String(32),nullable=False)
    mapping=Column(Text,nullable=False)
    rules=Column(Text,nullable=False)
    mapping_version=Column(Integer,nullable=False,default=1)
    extracted=Column(Integer,nullable=False,default=0)
    published=Column(Integer,nullable=False,default=0)
    __table_args__=Scoped.constraints(UniqueConstraint('tenant','scope','name'))
class Event(Scoped, Base):
    __tablename__='incremental_events'
    stream_id=Column(BINARY(16),nullable=False)
    seq=Column(Integer,nullable=False)
    business_key=Column(String(128),nullable=False)
    operation=Column(String(8),nullable=False)
    raw=Column(Text,nullable=False)
    canonical=Column(Text,nullable=False)
    lineage=Column(Text,nullable=False)
    mapping_version=Column(Integer,nullable=False)
    digest=Column(String(64),nullable=False)
    __table_args__=Scoped.constraints(ForeignKeyConstraint(['tenant','scope','stream_id'],['incremental_streams.tenant','incremental_streams.scope','incremental_streams.id']),UniqueConstraint('stream_id','seq'))

def convert(raw,mapping,rules):
    result={k:raw.get(v) for k,v in mapping.items()}
    from decimal import Decimal
    for rule in rules:
        field=rule['field']; value=result.get(field); kind=rule['kind']
        if kind=='required':
            if value is None or value=='': raise ValueError('required: '+field)
        elif kind=='nonnegative':
            n=Decimal(str(value))
            if not n.is_finite() or n<0: raise ValueError('nonnegative: '+field)
        elif kind=='enum':
            if value not in rule['values']: raise ValueError('enum: '+field)
        else: raise ValueError('unknown rule')
    return result

def ingest(s,stream,events,expected):
    # 调用者持有 stream 行锁；整页事件与游标同事务提交。
    if stream.extracted!=expected: raise ValueError('checkpoint conflict')
    mapping=json.loads(stream.mapping); rules=json.loads(stream.rules)
    for item in events:
        seq=item['seq']; op=item['op']; key=item['key']; raw=item.get('data',{})
        if type(seq)!=int or seq!=stream.extracted+1 or op not in ('upsert','delete') or not isinstance(key,str) or not 0<len(key)<=128: raise ValueError('invalid event sequence')
        canonical=convert(raw,mapping,rules) if op=='upsert' else {}
        lineage={k:{'source_field':v,'seq':seq,'mapping_version':stream.mapping_version} for k,v in mapping.items()} if op=='upsert' else {}
        s.add(Event(tenant=stream.tenant,scope=stream.scope,stream_id=stream.id,seq=seq,business_key=key,operation=op,raw=encode(raw),canonical=encode(canonical),lineage=encode(lineage),mapping_version=stream.mapping_version,digest=hashlib.sha256(encode(raw).encode()).hexdigest()))
        stream.extracted=seq

def publish(stream,through):
    if type(through)!=int or not stream.published<=through<=stream.extracted: raise ValueError('invalid publication checkpoint')
    stream.published=through

def materialize(s,stream):
    result={}
    for e in s.scalars(select(Event).where(Event.stream_id==stream.id,Event.seq<=stream.published).order_by(Event.seq)):
        if e.operation=='delete': result.pop(e.business_key,None)
        else: result[e.business_key]=json.loads(e.canonical)
    return result

class HTTPFeed:
    URLS={'hotel_canonical':'http://mock-pms:8090/canonical-events','hotel':'http://mock-pms:8090/events','decoration':'http://mock-erp:8091/events'}
    def page(self,source,after):
        import httpx
        r=httpx.get(self.URLS[source],params={'after':after},timeout=10,follow_redirects=False); r.raise_for_status(); return r.json()['events']

def pull(stream_id,tenant,scope,feed=None):
    # 网络调用在事务外；提交时重新校验游标与映射版本。
    with Session() as s:
        stream=s.scalar(select(Stream).where(Stream.id==stream_id,Stream.tenant==tenant,Stream.scope==scope))
        if not stream: raise ValueError('stream not found')
        after,source,version=stream.extracted,stream.source,stream.mapping_version
    events=(feed or HTTPFeed()).page(source,after)
    if len(events)>1000: raise ValueError('page limit')
    with Session.begin() as s:
        stream=s.scalar(select(Stream).where(Stream.id==stream_id,Stream.tenant==tenant,Stream.scope==scope).with_for_update())
        if stream.mapping_version!=version: raise ValueError('mapping conflict')
        ingest(s,stream,events,after)
        return {'extracted':stream.extracted,'published':stream.published,'count':len(events)}

class MySQLFeed:
    """Read a dedicated append-only outbox, never infer deletes from updated_at."""
    def page(self,source,after):
        import os
        from sqlalchemy import create_engine,text
        engine=create_engine(os.environ['INCREMENTAL_MYSQL_URL'])
        try:
            with engine.connect() as c:
                rows=c.execute(text('SELECT seq, business_key, operation, payload FROM v_incremental_events WHERE seq > :after ORDER BY seq LIMIT 1000'),{'after':after}).mappings()
                return [dict(seq=r['seq'],key=r['business_key'],op=r['operation'],data=json.loads(r['payload'])) for r in rows]
        finally: engine.dispose()

def replay_event(event):
    raw=json.loads(event.raw)
    if hashlib.sha256(encode(raw).encode()).hexdigest()!=event.digest: raise ValueError('raw digest mismatch')
    mapping={k:v['source_field'] for k,v in json.loads(event.lineage).items()}
    result={k:raw.get(v) for k,v in mapping.items()}
    if result!=json.loads(event.canonical): raise ValueError('replay mismatch')
    return result
