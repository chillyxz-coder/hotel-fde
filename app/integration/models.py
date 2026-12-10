"""Relational integration foundation. Scope is a composite foreign key, not a client assertion."""
from sqlalchemy import Column,String,Integer,Text,ForeignKeyConstraint,UniqueConstraint,DateTime,Numeric,BINARY,Boolean
from app.store import Base,uid
import uuid
from datetime import datetime

def new_id(): return uuid.UUID(uid()).bytes
class Scoped:
    id=Column(BINARY(16),primary_key=True,default=new_id)
    tenant=Column(String(64),nullable=False)
    scope=Column(String(64),nullable=False)
    @classmethod
    def constraints(cls,*extra):
        return (ForeignKeyConstraint(['tenant','scope'],['scope_locks.tenant','scope_locks.scope']),UniqueConstraint('tenant','scope','id'),*extra)
class Connector(Scoped,Base):
    __tablename__='integration_connectors'
    name=Column(String(100),nullable=False); source=Column(String(32),nullable=False); dataset=Column(String(32),nullable=False)
    mapping=Column(Text,nullable=False); mapping_version=Column(Integer,nullable=False,default=1)
    interval_seconds=Column(Integer,nullable=False,default=0); next_run=Column(DateTime,nullable=True)
    lease_token=Column(String(36)); lease_until=Column(DateTime); checkpoint=Column(String(100)); enabled=Column(Boolean,default=True,nullable=False)
    __table_args__=Scoped.constraints(UniqueConstraint('tenant','scope','name'))
class EntityMap(Scoped,Base):
    __tablename__='integration_entity_maps'
    connector_id=Column(BINARY(16),nullable=False); external_id=Column(String(128),nullable=False); internal_id=Column(String(128),nullable=False)
    __table_args__=Scoped.constraints(ForeignKeyConstraint(['tenant','scope','connector_id'],['integration_connectors.tenant','integration_connectors.scope','integration_connectors.id']),UniqueConstraint('connector_id','external_id'))
class Run(Scoped,Base):
    __tablename__='integration_runs'
    connector_id=Column(BINARY(16),nullable=False); status=Column(String(20),nullable=False); created=Column(DateTime,default=datetime.utcnow,nullable=False)
    entity_snapshot=Column(Text); mapping_version=Column(Integer,nullable=False); mapping_snapshot=Column(Text,nullable=False); raw_key=Column(String(200)); digest=Column(String(64)); batch_id=Column(String(36)); error=Column(String(100)); checkpoint_before=Column(String(100)); checkpoint_after=Column(String(100)); count=Column(Integer,default=0,nullable=False)
    __table_args__=Scoped.constraints(ForeignKeyConstraint(['tenant','scope','connector_id'],['integration_connectors.tenant','integration_connectors.scope','integration_connectors.id']))
class Fact(Scoped,Base):
    __tablename__='integration_fact_revisions'
    dataset=Column(String(32),nullable=False); business_key=Column(String(200),nullable=False); batch_id=Column(String(36),nullable=False); business_date=Column(String(10),nullable=False)
    sold_rooms=Column(Integer); sellable_rooms=Column(Integer); room_revenue=Column(Numeric(18,4)); commission=Column(Numeric(18,4)); marketing_cost=Column(Numeric(18,4)); refund_adjustment=Column(Numeric(18,4)); amount=Column(Numeric(18,4)); category=Column(String(32)); channel_code=Column(String(128)); source_ref=Column(String(128))
    __table_args__=Scoped.constraints(UniqueConstraint('tenant','scope','batch_id','dataset','business_key'))
