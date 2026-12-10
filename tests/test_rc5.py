import pytest,json
from sqlalchemy import create_engine,event,select
from sqlalchemy.orm import Session
from app.store import Base,ScopeLock,add
from app.integration.incremental import Stream,Event,ingest,publish,materialize
from app.platform_core.relational import BusinessIdentity
from app.mock_erp import events
from app.mock import events as hotel_events
@pytest.fixture
def db():
    e=create_engine('sqlite://'); event.listen(e,'connect',lambda c,r:c.execute('PRAGMA foreign_keys=ON')); Base.metadata.create_all(e)
    with Session(e) as s:
        s.add(ScopeLock(tenant='t',scope='s')); s.commit(); yield s

def stream(s,source='decoration'):
    mapping={'cost':'cost'} if source=='decoration' else {'cost':'revenue'}
    r=Stream(tenant='t',scope='s',name=source,source=source,mapping=json.dumps(mapping),rules='[{"field":"cost","kind":"nonnegative"}]'); s.add(r); s.commit(); return r

def test_erp_delete_and_checkpoints(db):
    r=stream(db); ingest(db,r,events(0)['events'],0); db.commit(); assert materialize(db,r)=={}
    publish(r,2); db.commit(); assert len(materialize(db,r))==2
    ingest(db,r,events(2)['events'],2); publish(r,4); db.commit(); assert materialize(db,r)=={'P1':{'cost':170000}}
    assert db.scalar(select(Event).where(Event.seq==3)).mapping_version==1

def test_atomic_page_failure(db):
    r=stream(db); page=events(0)['events']; page[1]['data']['cost']=-1
    with pytest.raises(ValueError): ingest(db,r,page,0)
    db.rollback(); assert r.extracted==0; assert not db.scalars(select(Event)).all()

def test_hotel_contract(db):
    r=stream(db,'hotel'); ingest(db,r,hotel_events(0)['events'],0); db.commit()
    with pytest.raises(ValueError): ingest(db,r,hotel_events(0)['events'],0)
    db.rollback(); publish(r,2); db.commit(); assert materialize(db,r)['1']['cost']==300

def test_identity(db):
    r=add(db,'t','s','task',{'status':'queued'}); db.commit(); identity=db.scalar(select(BusinessIdentity)); assert identity.legacy_id==r.id and identity.status=='queued' and len(identity.id)==16
