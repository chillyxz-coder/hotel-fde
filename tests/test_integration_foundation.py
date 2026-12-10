import pytest,uuid
from sqlalchemy import create_engine,event,select
from sqlalchemy.orm import Session
from app.store import Base,ScopeLock,add
from app.integration.models import Connector,EntityMap,Fact
from app.integration.service import transform,mapping_config,record_facts
from app.integration.connectors import FIELDS
from sqlalchemy.exc import IntegrityError

def test_mapping_and_quality():
    m=dict(zip(FIELDS['daily_rooms'].split(),['day','capacity','sold','revenue']))
    row=dict(day='2026-01-01',capacity=100,sold=70,revenue=21000,external_scope='PMS-A')
    with pytest.raises(ValueError): transform('daily_rooms',[row],m,{})
    assert transform('daily_rooms',[row],mapping_config('daily_rooms',m),{'PMS-A':'hotel-a'})[0]['sold_rooms']=='70'
    with pytest.raises(ValueError): transform('daily_rooms',[dict(row,sold=101)],m,{'PMS-A':'hotel-a'})

def test_relational_scope_and_revisions():
    e=create_engine('sqlite://')
    @event.listens_for(e,'connect')
    def fk(c,_): c.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(e)
    with Session(e) as s:
        s.add_all([ScopeLock(tenant='a',scope='h'),ScopeLock(tenant='b',scope='h')]);s.flush()
        c=Connector(tenant='a',scope='h',name='pms',source='rest',dataset='daily_rooms',mapping='{}');s.add(c);s.flush()
        assert uuid.UUID(bytes=c.id).version==7
        b=add(s,'a','h','batch',{});s.flush()
        payload={'dataset':'daily_rooms','rows':[dict(business_date='2026-01-01',sellable_rooms='100',sold_rooms='70',room_revenue='21000')]}
        record_facts(s,b,payload);s.flush();record_facts(s,b,payload);s.flush()
        assert len(list(s.scalars(select(Fact))))==1
        s.add(EntityMap(tenant='b',scope='h',connector_id=c.id,external_id='x',internal_id='h'))
        with pytest.raises(IntegrityError): s.flush()
