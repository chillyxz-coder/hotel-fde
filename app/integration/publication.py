"""Canonical stream publication. Scope lock serializes publication with batch confirmation."""
import json
from sqlalchemy import Column,String,Integer,Text, BINARY, ForeignKeyConstraint,UniqueConstraint,select
from app.store import Base,encode
from app.integration.models import Scoped
from app.integration.incremental import Stream,Event
from app.integration.connectors import KEYS,validate
class Binding(Scoped,Base):
    __tablename__='stream_bindings'
    stream_id=Column(BINARY(16),nullable=False)
    dataset=Column(String(32),nullable=False)
    __table_args__=Scoped.constraints(UniqueConstraint('tenant','scope','dataset'),ForeignKeyConstraint(['tenant','scope','stream_id'],['incremental_streams.tenant','incremental_streams.scope','incremental_streams.id']))
class Difference(Scoped,Base):
    __tablename__='reconciliation_differences'
    dataset=Column(String(32),nullable=False)
    business_key=Column(String(200),nullable=False)
    detail=Column(Text,nullable=False)

def overlay(s,tenant,scope,result):
    # A bound stream owns its dataset keys, including tombstones. Unbound streams remain isolated.
    for b in s.scalars(select(Binding).where(Binding.tenant==tenant,Binding.scope==scope)):
        stream=s.get(Stream,b.stream_id)
        for e in s.scalars(select(Event).where(Event.stream_id==stream.id,Event.seq<=stream.published).order_by(Event.seq)):
            key=tuple(json.loads(e.business_key))
            if len(key)!=len(KEYS[b.dataset]): raise ValueError('invalid canonical key')
            if e.operation=='delete': result[b.dataset].pop(key,None); continue
            rows,errors=validate(b.dataset,[json.loads(e.canonical)])
            if errors or tuple(rows[0][k] for k in KEYS[b.dataset])!=key: raise ValueError('invalid canonical event')
            result[b.dataset][key]=rows[0]
    return result

def reconcile(rows):
    from decimal import Decimal
    daily={r['business_date']:(Decimal(r['sold_rooms']),Decimal(r['room_revenue'])) for r in rows['daily_rooms']}
    channels={}
    for r in rows['channel_daily']:
        d=r['business_date']; a,b=channels.get(d,(Decimal(0),Decimal(0))); channels[d]=(a+Decimal(r['sold_rooms']),b+Decimal(r['room_revenue']))
    return [{'date':d,'daily':daily.get(d),'channels':channels.get(d)} for d in sorted(daily.keys()|channels.keys()) if daily.get(d)!=channels.get(d)]
