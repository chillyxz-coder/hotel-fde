import os,hashlib,json,time,io,csv
from fastapi import FastAPI,Depends,HTTPException,UploadFile,File,Form,Header
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer
import jwt
from argon2 import PasswordHasher
from sqlalchemy import select
from app.store import *
from app.platform_core.registry import Registry
from app.platform_core.state import transition
from app.industries.hotel.metrics import HotelPlugin,bridge
from app.industries.decoration_demo.metrics import DecorationPlugin
from app.integration.connectors import parse,validate,KEYS,RestConnector,MySQLConnector
app=FastAPI(title='Hotel Workbench V0.1.0 engineering candidate')
registry=Registry(); registry.register(HotelPlugin()); registry.register(DecorationPlugin())
secret=os.getenv('JWT_SECRET','local-development-only-change-me'); ph=PasswordHasher(); bearer=HTTPBearer()
@app.on_event('startup')
def init():
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        for name,role,tenant,scope in [('admin','admin','demo','hotel-a'),('finance','finance','demo','hotel-a'),('manager','manager','demo','hotel-a'),('other','manager','other','hotel-b')]:
            if not s.get(ScopeLock,(tenant,scope)): s.add(ScopeLock(tenant=tenant,scope=scope)); s.flush()
            if not s.get(MODELS["user"],name): add(s,tenant,scope,'user',{'role':role,'password':ph.hash(os.getenv('DEMO_PASSWORD','DemoPass123!'))},name)
def db():
    with Session.begin() as s: yield s

def auth(t=Depends(bearer)):
    try: return jwt.decode(t.credentials,secret,algorithms=['HS256'])
    except Exception: raise HTTPException(401,'invalid token')
def scope(u,h):
    if u['scope']!=h: raise HTTPException(403,'scope denied')
def role(u,*roles):
    if u['role'] not in roles: raise HTTPException(403,'role denied')
def get(s,u,id,kind,lock=False):
    m=MODELS[kind]; q=select(m).where(m.id==id,m.tenant==u['tenant'],m.scope==u['scope'])
    r=s.scalar(q.with_for_update() if lock else q)
    if not r: raise HTTPException(404,'not found')
    return r
def audit(s,u,op,id): add(s,u['tenant'],u['scope'],'audit',{'actor':u['sub'],'operation':op,'object':id,'time':time.time()})
@app.get('/health')
def health(): return {'status':'ok'}
@app.post('/api/v1/auth/login')
def login(p:dict,s=Depends(db)):
    r=s.get(MODELS['user'],p.get('username',''))
    try:
        if not r or r.kind!='user': raise ValueError()
        ph.verify(body(r)['password'],p['password'])
    except Exception: raise HTTPException(401,'invalid credentials')
    u={'sub':r.id,'tenant':r.tenant,'scope':r.scope,'role':body(r)['role'],'exp':int(time.time())+3600}; audit(s,u,'login',r.id); return {'token':jwt.encode(u,secret,algorithm='HS256')}
@app.get('/api/v1/hotels')
def hotels(u=Depends(auth)): return [{'id':u['scope'],'name':u['scope']}]
@app.get('/api/v1/industries')
def industries(u=Depends(auth)): return [{'key':'hotel','version':'1'}]
def lock_scope(s,u,h):
    # Serialize publication and idempotency checks within one hotel.
    s.execute(select(ScopeLock).where(ScopeLock.tenant==u['tenant'],ScopeLock.scope==h).with_for_update()).scalar_one()

def stage(s,u,h,kind,rows,digest,raw_key=None):
    lock_scope(s,u,h)
    if kind not in KEYS: raise HTTPException(422,'unknown dataset')
    for r in query(s,u['tenant'],h,'batch'):
        if body(r)['sha256']==digest and body(r)['dataset']==kind: return body(r)
    clean,errors=validate(kind,rows); r=add(s,u['tenant'],h,'batch',dict(dataset=kind,rows=clean,errors=errors,status='invalid' if errors or not clean else 'pending',sha256=digest,raw_key=raw_key,created=time.time())); audit(s,u,'import',r.id); return body(r)
@app.post('/api/v1/hotels/{h}/imports')
async def upload(h:str,file:UploadFile=File(...),type:str=Form(...),u=Depends(auth),s=Depends(db)):
    scope(u,h); role(u,'finance','admin'); data=await file.read(20_000_001)
    if len(data)>20_000_000 or not file.filename.endswith(('.csv','.xlsx')): raise HTTPException(422,'file limit/type')
    try: rows=parse(data,file.filename)
    except Exception: raise HTTPException(422,'invalid file')
    if len(rows)>100000: raise HTTPException(422,'row limit')
    from app.integration.archive import archive
    return stage(s,u,h,type,rows,hashlib.sha256(data).hexdigest(),archive(u['tenant'],h,data))
@app.post('/api/v1/hotels/{h}/sync/{kind}')
def sync(h:str,kind:str,u=Depends(auth),s=Depends(db)):
    scope(u,h); role(u,'finance','admin')
    if kind not in KEYS: raise HTTPException(422,'unknown dataset')
    from app.integration.archive import archive
    rows=(MySQLConnector() if kind=='expenses' else RestConnector()).fetch(kind)
    if len(rows)>100000: raise HTTPException(422,'row limit')
    raw=encode(rows).encode(); result=stage(s,u,h,kind,rows,hashlib.sha256(raw).hexdigest(),archive(u['tenant'],h,raw))
    add(s,u['tenant'],h,'sync_run',{'dataset':kind,'batch_id':result['id'],'count':len(rows),'status':'staged','time':time.time()})
    return result
@app.get('/api/v1/imports/{id}')
def batch(id:str,u=Depends(auth),s=Depends(db)): return body(get(s,u,id,'batch'))
# 分析和仪表盘共用正式发布的数据视图，由集成层合成已发布事实。
def current(s,u,h):
    from app.integration.service import published_facts
    return published_facts(s,u['tenant'],h)
@app.post('/api/v1/imports/{id}/confirm')
def confirm(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'finance','admin'); lock_scope(s,u,u['scope']); r=get(s,u,id,'batch',True); b=body(r)
    if b['status']=='confirmed': return b
    if b['status']!='pending': raise HTTPException(409,'invalid batch')
    k=b['dataset']; keys={tuple(x[f] for f in KEYS[k]) for x in current(s,u,r.scope)[k]}
    if not p.get('replace') and any(tuple(x[f] for f in KEYS[k]) in keys for x in b['rows']): raise HTTPException(409,'replacement required')
    from app.integration.service import record_facts
    record_facts(s,r,b)
    b.update(status='confirmed',published=time.time()); r.body=encode(b); audit(s,u,'confirm',id); return b
@app.post('/api/v1/imports/{id}/revoke')
def revoke(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'finance','admin'); lock_scope(s,u,u['scope']); r=get(s,u,id,'batch',True); b=body(r)
    if b['status']!='confirmed' or not p.get('reason'): raise HTTPException(409,'reason/status')
    b.update(status='revoked',reason=p['reason']); r.body=encode(b); audit(s,u,'revoke',id); return b

def window(rows,start,end): return {k:[r for r in v if start<=r['business_date']<=end] for k,v in rows.items()}
@app.get('/api/v1/hotels/{h}/metrics')
def metrics(h:str,start:str,end:str,u=Depends(auth),s=Depends(db)):
    scope(u,h); return registry.compute('hotel',window(current(s,u,h),start,end))
# 异步分析入口。客户端用返回的任务 ID 查询进度，完成后再按 report_id 读取报告。
@app.post('/api/v1/hotels/{h}/analyses',status_code=202)
def analysis(h:str,p:dict,u=Depends(auth),s=Depends(db),idempotency_key:str=Header(...)):
    scope(u,h)
    from datetime import date
    try:
        for a,b in [('start','end'),('baseline_start','baseline_end')]:
            if not 0<=(date.fromisoformat(p[b])-date.fromisoformat(p[a])).days<=366: raise ValueError()
    except (ValueError,KeyError,TypeError): raise HTTPException(422,'invalid date window')
    # 同一门店的发布、快照读取与幂等检查使用门店锁串行化。
    # 快照随任务保存，后续导入或流发布不会改变该任务重试时读取的数据。
    lock_scope(s,u,h); rows=current(s,u,h)
    for r in query(s,u['tenant'],h,'task'):
        # 同一租户与门店内，相同幂等键及参数复用原任务和原快照。键相同但参数变化时返回冲突。
        if body(r)['key']==idempotency_key:
            if body(r)['params']!=p: raise HTTPException(409,'idempotency conflict')
            return body(r)
    # 任务、Outbox 和审计随请求事务提交，dispatcher 随后读取 Outbox 投递到 Celery。
    r=add(s,u['tenant'],h,'task',{'key':idempotency_key,'status':'queued','snapshot':rows,'params':p}); add(s,u['tenant'],h,'outbox',{'task_id':r.id,'status':'pending'}); audit(s,u,'analysis',r.id); return body(r)
@app.get('/api/v1/analyses/{id}')
def task(id:str,u=Depends(auth),s=Depends(db)): return body(get(s,u,id,'task'))
@app.get('/api/v1/reports/{id}')
def report(id:str,u=Depends(auth),s=Depends(db)): return body(get(s,u,id,'report'))
# 改善行动通过独立的业务 API 创建草稿，报告分析图只负责产出分析结果。
@app.post('/api/v1/actions')
def action(p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'manager','admin'); r=add(s,u['tenant'],u['scope'],'action',{'target':p,'creator':u['sub'],'status':'draft','version':1}); return body(r)
@app.post('/api/v1/actions/{id}/transition')
def move(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    r=get(s,u,id,'action',True)
    if p['action'] in ('approve','reject'): role(u,'admin')
    else: role(u,'manager','admin')
    if p['action']=='evaluate': raise HTTPException(409,'use evaluation endpoint')
    if p['action']=='complete' and not p.get('evidence'): raise HTTPException(422,'manual evidence required')
    try: b=transition(body(r),p['action'],u['sub'],p['expected_version'])
    except ValueError as e: raise HTTPException(409,str(e))
    if p['action']=='approve': b['approval']={'actor':u['sub'],'target':b['target'],'version':b['version']}
    b['evidence']=p.get('evidence',b.get('evidence')); r.body=encode(b); audit(s,u,p['action'],id); return b
@app.post('/api/v1/actions/{id}/evaluate')
def evaluate(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'manager','admin'); r=get(s,u,id,'action',True); b=body(r)
    if b['status']!='completed': raise HTTPException(409,'not completed')
    b.update(status='evaluated',version=b['version']+1,evaluation={'status':'observation_only' if p.get('baseline') is not None and p.get('observed') is not None else 'not_evaluable','input':p,'limitations':'No causal attribution'}); r.body=encode(b); audit(s,u,'evaluate',id); return b
@app.get('/api/v1/audit-logs')
def audits(u=Depends(auth),s=Depends(db)): role(u,'admin'); return [body(r) for r in query(s,u['tenant'],u['scope'],'audit')]
# 此端点返回静态能力目录和模式，实际分析图没有通过该端点发现或执行工具。
@app.get('/api/v1/tools')
def tools(u=Depends(auth)): return [{'id':'hotel.metrics','mode':'read'},{'id':'hotel.improvement','mode':'draft'}]

@app.post('/api/v1/analyses/{id}/cancel')
def cancel(id:str,u=Depends(auth),s=Depends(db)):
    r=get(s,u,id,'task',True); b=body(r)
    if b['status'] not in ('queued','running'): raise HTTPException(409,'task is terminal')
    # 取消通过任务状态阻止后续领取和结果写回。已开始的计算可能继续运行到返回。
    b['status']='cancelled'; r.body=encode(b); audit(s,u,'cancel',id); return b

@app.get('/api/v1/hotels/{h}/anomalies')
def anomalies(h:str,start:str,end:str,u=Depends(auth),s=Depends(db)):
    from app.industries.hotel.anomalies import detect
    scope(u,h); lock_scope(s,u,h)
    existing={body(r)['rule_key']:r for r in query(s,u['tenant'],h,'anomaly') if 'rule_key' in body(r)}
    result=[]
    for item in detect(current(s,u,h),start,end):
        key=item.pop('id'); r=existing.get(key)
        if not r: r=add(s,u['tenant'],h,'anomaly',dict(item,rule_key=key,status='open'))
        else:
            old=body(r); changed=any(old.get(k)!=v for k,v in item.items())
            if changed: r.body=encode(dict(item,rule_key=key,status='open'))
        result.append(body(r))
    return result

@app.get('/api/v1/actions')
def actions(u=Depends(auth),s=Depends(db)):
    return [body(r) for r in query(s,u['tenant'],u['scope'],'action')]

@app.post('/api/v1/anomalies/{id}/review')
def review(id:str,p:dict,u=Depends(auth),s=Depends(db)):
    role(u,'manager','admin'); r=get(s,u,id,'anomaly',True); b=body(r)
    if p.get('status') not in ('confirmed','ignored') or not str(p.get('reason','')).strip(): raise HTTPException(422,'status and reason required')
    b.update(status=p['status'],reason=p['reason'],reviewer=u['sub']); r.body=encode(b); audit(s,u,'review_anomaly',id); return b

@app.get('/api/v1/sync-runs')
def sync_runs(u=Depends(auth),s=Depends(db)):
    role(u,'finance','admin'); return [body(r) for r in query(s,u['tenant'],u['scope'],'sync_run')]

from app.integration.routes import router as integration_router
app.include_router(integration_router)

from app.integration.stream_routes import router as stream_router
app.include_router(stream_router)
from app.platform_core import relational
