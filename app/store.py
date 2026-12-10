import os,json,uuid,time
from sqlalchemy import create_engine,Column,String,Text,Integer,select,UniqueConstraint,ForeignKey,DateTime,Numeric,LargeBinary
from sqlalchemy.orm import declarative_base,sessionmaker
from decimal import Decimal
Base=declarative_base()
engine=create_engine(os.getenv('DATABASE_URL','sqlite:///local.db'),pool_pre_ping=True)
Session=sessionmaker(engine,expire_on_commit=False)
# Separate aggregate tables prevent mixing unrelated business objects.
class Aggregate:
    id=Column(String(36),primary_key=True)
    tenant=Column(String(64),nullable=False,index=True)
    scope=Column(String(64),nullable=False,index=True)
    body=Column(Text,nullable=False)
    version=Column(Integer,default=1,nullable=False)
    @property
    def kind(self): return self.__tablename__

class Record(Base):
    __tablename__='records'
    id=Column(String(36),primary_key=True); tenant=Column(String(64),index=True); scope=Column(String(64),index=True); kind=Column(String(64),index=True); body=Column(Text); version=Column(Integer,default=1)
# Aggregate-specific persistence; payloads remain versioned JSON for compatibility.
MODELS={}
for name in ('user','batch','task','report','action','audit','anomaly','goal','sync_run','outbox'):
    MODELS[name]=type(name.title(),(Aggregate,Base),{'__tablename__':name})

class ScopeLock(Base):
    __tablename__='scope_locks'
    tenant=Column(String(64),primary_key=True)
    scope=Column(String(64),primary_key=True)

def uid():
    # UUIDv7 时间排序，保留随机位。
    x=uuid.uuid4().int; return str(uuid.UUID(int=((int(time.time()*1000)&((1<<48)-1))<<80)|(7<<76)|(x&((1<<76)-1))&~(3<<62)|(2<<62)))
def encode(x): return json.dumps(x,default=lambda v:str(v),ensure_ascii=False)
def add(s,tenant,scope,kind,body,id=None):
    r=MODELS[kind](id=id or uid(),tenant=tenant,scope=scope,body=encode(body)); s.add(r); return r

def body(r): return {'id':r.id,**json.loads(r.body)}
def query(s,tenant,scope,kind): return s.scalars(select(MODELS[kind]).where(MODELS[kind].tenant==tenant,MODELS[kind].scope==scope)).all()
