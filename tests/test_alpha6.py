import json,pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.store import Base,ScopeLock,add
from app.integration.incremental import Stream,ingest,publish,Event,replay_event
from app.integration.publication import Binding,reconcile
from app.integration.service import published_facts,record_facts
from app.mock import canonical_events
from app.platform_core.agent.contracts import Manifest,Registry
from app.industries.hotel.metrics import HotelPlugin

def test_publication():
    e=create_engine('sqlite://'); Base.metadata.create_all(e)
    with Session(e) as s:
        s.add(ScopeLock(tenant='t',scope='h')); s.flush()
        row=dict(business_date='2026-11-01',sellable_rooms='100',sold_rooms='70',room_revenue='21000')
        b=dict(dataset='daily_rooms',rows=[row],status='confirmed',published=1)
        batch=add(s,'t','h','batch',b); s.flush(); record_facts(s,batch,b)
        r=Stream(tenant='t',scope='h',name='canonical',source='hotel_canonical',mapping=json.dumps({k:k for k in row}),rules='[]'); s.add(r); s.flush(); s.add(Binding(tenant='t',scope='h',stream_id=r.id,dataset='daily_rooms')); s.flush()
        assert published_facts(s,'t','h')['daily_rooms']==[row]
        for i,expected in enumerate(['80','90',None]):
            ingest(s,r,canonical_events(i)['events'],i); publish(r,i+1); s.flush()
            rows=published_facts(s,'t','h'); assert (rows['daily_rooms'][0]['sold_rooms'] if rows['daily_rooms'] else None)==expected
            if expected: assert reconcile(rows)[0]['date']=='2026-11-01'
        assert replay_event(s.query(Event).filter_by(seq=1).one())['sold_rooms']==80
        assert not published_facts(s,'other','h')['daily_rooms']

def test_registry():
    class Plugin:
        manifest=Manifest('hotel','1')
        def tools(self): return {'hotel.read':object()}
    r=Registry(); r.register(Plugin()); assert r.resolve('hotel').manifest.version=='1'
    with pytest.raises(ValueError): r.register(Plugin())
    class Bad(Plugin):
        manifest=Manifest('decoration','1')
    with pytest.raises(ValueError): r.register(Bad())
