import uuid,json
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from app.main import auth,db,role,audit,lock_scope
from app.store import encode
from app.integration.incremental import Stream,Event,pull,publish,materialize,HTTPFeed
router=APIRouter(prefix='/api/v1/streams')
def lookup(s,u,id):
    try: key=uuid.UUID(id).bytes
    except ValueError: raise HTTPException(404,'not found')
    r=s.scalar(select(Stream).where(Stream.id==key,Stream.tenant==u['tenant'],Stream.scope==u['scope']).with_for_update())
    if not r: raise HTTPException(404,'not found')
    return r
@router.post('')
def create(p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'admin'); lock_scope(s,u,u['scope'])
    if p.get('source') not in HTTPFeed.URLS or not isinstance(p.get('mapping'),dict) or not p['mapping'] or not isinstance(p.get('name'),str) or not 0<len(p['name'])<=100: raise HTTPException(422,'invalid stream')
    if any(not isinstance(k,str) or not isinstance(v,str) for k,v in p['mapping'].items()): raise HTTPException(422,'invalid mapping')
    rules=p.get('rules',[])
    if not isinstance(rules,list) or any(not isinstance(r,dict) or r.get('field') not in p['mapping'] or r.get('kind') not in ('required','nonnegative','enum') or (r.get('kind')=='enum' and not isinstance(r.get('values'),list)) for r in rules): raise HTTPException(422,'invalid rules')
    if s.scalar(select(Stream.id).where(Stream.tenant==u['tenant'],Stream.scope==u['scope'],Stream.name==p['name'])): raise HTTPException(409,'duplicate')
    r=Stream(tenant=u['tenant'],scope=u['scope'],name=p['name'],source=p['source'],mapping=encode(p['mapping']),rules=encode(rules)); s.add(r); s.flush(); id=str(uuid.UUID(bytes=r.id)); audit(s,u,'stream_create',id); return {'id':id}
@router.post('/{id}/pull')
def sync(id:str,u=Depends(auth)):
    role(u,'admin','finance')
    try: return pull(uuid.UUID(id).bytes,u['tenant'],u['scope'])
    except ValueError as e: raise HTTPException(409,str(e))
@router.post('/{id}/publish')
def confirm(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'admin','finance'); lock_scope(s,u,u['scope']); r=lookup(s,u,id)
    try: publish(r,p.get('through'))
    except ValueError as e: raise HTTPException(409,str(e))
    from app.integration.service import published_facts
    from app.integration.publication import reconcile,Difference
    try: differences=reconcile(published_facts(s,u['tenant'],u['scope']))
    except ValueError as e: raise HTTPException(422,str(e))
    for d in differences: s.add(Difference(tenant=u['tenant'],scope=u['scope'],dataset='rooms_channels',business_key=d['date'],detail=encode(d)))
    audit(s,u,'stream_publish',id); return {'published':r.published}
@router.get('/{id}')
def view(id:str,u=Depends(auth),s=Depends(db)):
    role(u,'admin','finance'); r=lookup(s,u,id); return {'extracted':r.extracted,'published':r.published,'records':materialize(s,r),'events':[{'seq':e.seq,'key':e.business_key,'operation':e.operation,'lineage':json.loads(e.lineage),'digest':e.digest} for e in s.scalars(select(Event).where(Event.stream_id==r.id).order_by(Event.seq))]}

@router.post('/{id}/bind')
def bind(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    from app.integration.publication import Binding
    from app.integration.connectors import FIELDS
    role(u,'admin'); lock_scope(s,u,u['scope']); r=lookup(s,u,id)
    dataset=p.get('dataset')
    if r.source!='hotel_canonical' or dataset not in FIELDS or set(json.loads(r.mapping))!=set(FIELDS[dataset].split()) or r.published: raise HTTPException(422,'invalid binding')
    if s.scalar(select(Binding).where(Binding.tenant==r.tenant,Binding.scope==r.scope,Binding.dataset==dataset)): raise HTTPException(409,'dataset already bound')
    s.add(Binding(tenant=r.tenant,scope=r.scope,stream_id=r.id,dataset=dataset)); audit(s,u,'stream_bind',id); return {'dataset':dataset}
