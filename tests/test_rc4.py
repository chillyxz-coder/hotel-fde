from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.store import Base,ScopeLock,add,encode
from app.integration.service import record_facts,published_facts
from app.integration.connectors import validate

def test_typed_publication_and_revoke():
    e=create_engine('sqlite://'); Base.metadata.create_all(e)
    with Session(e) as s:
        s.add(ScopeLock(tenant='a',scope='h')); s.flush()
        rows=[dict(business_date='2026-01-01',sellable_rooms='100',sold_rooms='70',room_revenue='21000')]
        b=dict(dataset='daily_rooms',rows=rows,status='confirmed',published=1)
        r=add(s,'a','h','batch',b); s.flush(); record_facts(s,r,b); s.flush()
        assert published_facts(s,'a','h')['daily_rooms']==rows
        assert not published_facts(s,'b','h')['daily_rooms']
        b['status']='revoked';r.body=encode(b);s.flush()
        assert not published_facts(s,'a','h')['daily_rooms']

def test_numeric_canonicalization():
    rows=[dict(business_date='2026-01-01',sellable_rooms='100.0',sold_rooms='70',room_revenue='21000.0000')]
    assert validate('daily_rooms',rows)[0][0]['room_revenue']=='21000'
    rows[0]['room_revenue']='1.00001';assert validate('daily_rooms',rows)[1]
