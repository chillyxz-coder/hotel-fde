from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.store import Base,add,body,MODELS
from app.platform_core.jobs import claim,finish
from app.platform_core.evidence import attach,verify

def test_fencing_and_duplicate():
    e=create_engine('sqlite://'); Base.metadata.create_all(e)
    with Session(e) as s:
        r=add(s,'t','h','task',{'status':'queued'}); s.flush(); id=r.id
        a=claim(s,id,0); s.flush(); assert claim(s,id,1) is None
        b=claim(s,id,301); s.flush(); assert a['claim_token']!=b['claim_token']
        assert not finish(s,id,a['claim_token'],result={})
        assert finish(s,id,b['claim_token'],result={'ok':True}); s.flush()
        assert not finish(s,id,b['claim_token'],result={})
        assert body(r)['status']=='succeeded'

def test_retry_limit():
    e=create_engine('sqlite://'); Base.metadata.create_all(e)
    with Session(e) as s:
        r=add(s,'t','h','task',{'status':'queued'}); s.flush()
        for i in range(3):
            a=claim(s,r.id,i); s.flush(); assert finish(s,r.id,a['claim_token'],error='Timeout'); s.flush()
        assert body(r)['status']=='failed'

def test_evidence():
    m=dict(revenue=1,profit=0,OCC=None,ADR=None,RevPAR=None)
    r=attach({'before':m,'after':m,'bridge':None},{})
    assert verify(r['findings'],r['evidence'])
    r['findings'][0]['value']=99
    assert not verify(r['findings'],r['evidence'])
