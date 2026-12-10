"""关系型迁移桥：业务标识与状态索引，保留旧 API 的文档载荷。"""
from sqlalchemy import Column,String,BINARY,ForeignKeyConstraint,UniqueConstraint,select,event
from app.store import Base,MODELS,ScopeLock,uid
import uuid,json
class BusinessIdentity(Base):
    __tablename__='business_identities'
    id=Column(BINARY(16),primary_key=True,default=lambda:uuid.UUID(uid()).bytes)
    tenant=Column(String(64),nullable=False); scope=Column(String(64),nullable=False)
    kind=Column(String(32),nullable=False); legacy_id=Column(String(36),nullable=False)
    status=Column(String(32)); actor=Column(String(64)); role=Column(String(32))
    __table_args__=(ForeignKeyConstraint(['tenant','scope'],['scope_locks.tenant','scope_locks.scope']),UniqueConstraint('tenant','scope','kind','legacy_id'))
def project(connection,kind,row):
    table=BusinessIdentity.__table__; b=json.loads(row['body']); key={k:row[k] for k in ('tenant','scope')}; key.update(kind=kind,legacy_id=row['id'])
    where=[table.c[k]==v for k,v in key.items()]; values=dict(status=b.get('status'),actor=b.get('actor',b.get('creator')),role=b.get('role'))
    if connection.execute(select(table.c.id).where(*where)).first(): connection.execute(table.update().where(*where).values(**values))
    else: connection.execute(table.insert().values(**key,**values))
def hook(mapper,connection,target):
    project(connection,target.kind,dict(id=target.id,tenant=target.tenant,scope=target.scope,body=target.body))
# 同一事务更新索引；不是第二套独立业务写入接口。
for model in MODELS.values():
    event.listen(model,'after_insert',hook); event.listen(model,'after_update',hook)
