"""Scoped configuration and execution endpoints. No arbitrary URL, SQL or credentials."""
import uuid,json
from datetime import datetime
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from app.main import auth,db,role,lock_scope,stage,audit
from app.integration.models import Connector,EntityMap,Run
from app.integration.service import mapping_config,serialize,run_sync,run_view,execute_sync
from app.store import encode
router=APIRouter(prefix='/api/v1/integration')
def lookup(s,u,model,id):
    try: key=uuid.UUID(id).bytes
    except ValueError: raise HTTPException(404,'not found')
    r=s.scalar(select(model).where(model.id==key,model.tenant==u['tenant'],model.scope==u['scope']).with_for_update())
    if r is None: raise HTTPException(404,'not found')
    return r
@router.post('/connectors')
def create(p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'admin'); lock_scope(s,u,u['scope'])
    try:
        name=p['name']; source=p['source']; dataset=p['dataset']; interval=int(p.get('interval_seconds',0)); mapping=mapping_config(dataset,p['mapping'])
        if not isinstance(name,str) or not 0<len(name)<=100 or source not in ('rest','mysql') or (source=='mysql')!=(dataset=='expenses') or not (interval==0 or 60<=interval<=86400): raise ValueError()
    except (KeyError,ValueError,TypeError): raise HTTPException(422,'invalid configuration')
    if s.scalar(select(Connector.id).where(Connector.tenant==u['tenant'],Connector.scope==u['scope'],Connector.name==name)): raise HTTPException(409,'duplicate name')
    c=Connector(tenant=u['tenant'],scope=u['scope'],name=name,source=source,dataset=dataset,mapping=encode(mapping),interval_seconds=interval,next_run=datetime.utcnow() if interval else None); s.add(c); s.flush(); audit(s,u,'connector_create',str(uuid.UUID(bytes=c.id))); return serialize(c)
@router.get('/connectors')
def listing(u=Depends(auth),s=Depends(db)):
    role(u,'admin','finance'); return [serialize(c) for c in s.scalars(select(Connector).where(Connector.tenant==u['tenant'],Connector.scope==u['scope']))]
@router.put('/connectors/{id}/mapping')
def update(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'admin'); lock_scope(s,u,u['scope']); c=lookup(s,u,Connector,id)
    if p.get('expected_version')!=c.mapping_version: raise HTTPException(409,'version conflict')
    try: c.mapping=encode(mapping_config(c.dataset,p['mapping']))
    except (KeyError,ValueError): raise HTTPException(422,'invalid mapping')
    c.mapping_version+=1; audit(s,u,'mapping_update',id); return serialize(c)
@router.post('/connectors/{id}/entities')
def entity(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'admin'); lock_scope(s,u,u['scope']); c=lookup(s,u,Connector,id); ext=p.get('external_id')
    if not isinstance(ext,str) or not 0<len(ext)<=128: raise HTTPException(422,'invalid external id')
    if not s.scalar(select(EntityMap.id).where(EntityMap.connector_id==c.id,EntityMap.external_id==ext)):
        s.add(EntityMap(tenant=c.tenant,scope=c.scope,connector_id=c.id,external_id=ext,internal_id=c.scope))
    audit(s,u,'entity_map',id); return {'external_id':ext,'internal_id':c.scope}
@router.post('/connectors/{id}/run')
def run(id:str,u=Depends(auth),s=Depends(db)):
    role(u,'admin','finance')
    try: return execute_sync(uuid.UUID(id).bytes,u,stage)
    except ValueError as e: raise HTTPException(409,str(e))

@router.get('/runs')
def runs(u=Depends(auth),s=Depends(db)):
    role(u,'admin','finance'); return [run_view(r) for r in s.scalars(select(Run).where(Run.tenant==u['tenant'],Run.scope==u['scope']).order_by(Run.created.desc()).limit(100))]
@router.post('/runs/{id}/replay')
def replay(id:str,u=Depends(auth),s=Depends(db)):
    role(u,'admin')
    try: key=uuid.UUID(id).bytes
    except ValueError: raise HTTPException(404,'not found')
    with __import__('app.store',fromlist=['Session']).Session() as read:
        r=read.scalar(select(Run).where(Run.id==key,Run.tenant==u['tenant'],Run.scope==u['scope']))
        if not r: raise HTTPException(404,'not found')
        connector_id=r.connector_id
    try: return execute_sync(connector_id,u,stage,replay_id=key)
    except ValueError as e: raise HTTPException(409,str(e))
