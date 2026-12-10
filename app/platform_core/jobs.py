"""数据库租约与 fencing token：计算期间不持有数据库锁。"""
import time
from sqlalchemy import select
from app.store import MODELS,body,encode,add,uid
LEASE=300
MAX_ATTEMPTS=3

def locked(s,id):
    return s.scalar(select(MODELS['task']).where(MODELS['task'].id==id).with_for_update())

def claim(s,id,now=None):
    now=time.time() if now is None else now
    r=locked(s,id)
    if not r: return None
    b=body(r)
    # 只有排队任务或租约过期的运行任务可以领取。行锁使状态检查和租约更新原子完成。
    if b['status']!='queued' and not (b['status']=='running' and b.get('lease_until',0)<=now): return None
    if b.get('attempts',0)>=MAX_ATTEMPTS:
        b.update(status='failed',error='attempt limit'); r.body=encode(b); return None
    # 每次领取生成新 fencing token。旧 Worker 恢复运行后，手上的 token 已无法写回。
    b.update(status='running',attempts=b.get('attempts',0)+1,lease_until=now+LEASE,claim_token=uid())
    r.body=encode(b); return b

def finish(s,id,token,result=None,error=None):
    r=locked(s,id)
    if not r: return False
    b=body(r)
    # 写回时重新检查状态和执行权。取消后、其他 Worker 接管后或任务已写完时，都丢弃本次结果。
    if b['status']!='running' or b.get('claim_token')!=token: return False
    if error:
        b.update(status='queued' if b['attempts']<MAX_ATTEMPTS else 'failed',error=error)
    else:
        # 报告与成功状态在同一事务提交，查询者看到 succeeded 时可按 report_id 读取报告。
        rep=add(s,r.tenant,r.scope,'report',result,id='report-'+id[:29]); b.update(status='succeeded',report_id=rep.id,error=None)
    r.body=encode(b); return True

def due(b,now):
    return b['status']=='queued' or (b['status']=='running' and b.get('lease_until',0)<=now)
