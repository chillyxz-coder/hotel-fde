from app.platform_core import relational
import os,time
from celery import Celery
from sqlalchemy import select
from app.store import *
from app.industries.hotel.metrics import HotelPlugin,bridge
celery=Celery('hotel',broker=os.getenv('REDIS_URL','redis://redis:6379/0'))
# 延迟确认消息，Worker 丢失时允许重投。消息可能重复到达，执行权由数据库租约判定。
celery.conf.update(task_acks_late=True,task_reject_on_worker_lost=True)
# 学习入口：输入是任务保存的 snapshot 和 params，输出是带证据的报告。
# 此版图固定执行 compute → evidence，不调用模型、工具发现或动态调查循环。
# 设计稿 §17 的模型与工具网关属于扩展契约，阅读时可先对照本文件的实际调用。
def calculate(data):
    from langgraph.graph import StateGraph,START,END
    from typing import TypedDict
    # State 声明图节点间传递的字段。初始输入提供 snapshot、params，compute 写入 result。
    # TypedDict 表达字段类型，日期和业务范围的检查在 API 层完成。
    class State(TypedDict):
        snapshot:dict
        params:dict
        result:dict
    def compute(state):
        # 两个期间共用提交时保存的数据和同一指标口径。重试也从任务快照取数。
        # API 的 start/end 是当前期，baseline_start/baseline_end 是基准期。
        p=state['params']; rows=state['snapshot']; plugin=HotelPlugin()
        # 按营业日做闭区间筛选。规范的 ISO 日期字符串可以按字典序比较。
        def period(a,b): return plugin.compute({k:[r for r in v if a<=r['business_date']<=b] for k,v in rows.items()})
        a=period(p['baseline_start'],p['baseline_end']); b=period(p['start'],p['end'])
        # 两期都通过对账才生成利润桥。对账失败仍保留已算出的单期指标供排查。
        return {'result':{'before':a,'after':b,'bridge':bridge(a,b) if a['quality'] and b['quality'] else None,'note':'确定性报告；会计分解不代表因果；利润代理值非GOP'}}
    from app.platform_core.evidence import attach,verify
    def evidence(state):
        # 先生成证据字典和事实列表，再对照引用和值。校验失败抛出异常，由任务层处理。
        result=attach(state['result'],state['snapshot'])
        if not verify(result['findings'],result['evidence']): raise ValueError('invalid evidence')
        return {'result':result}
    g=StateGraph(State); g.add_node('compute',compute); g.add_node('evidence',evidence); g.add_edge(START,'compute'); g.add_edge('compute','evidence'); g.add_edge('evidence',END); return g.compile().invoke(data)['result']
from app.platform_core.jobs import claim,finish,due
# 任务消息只传任务 ID。租约领取和结果写回各用短事务，图运行期间不占用任务行锁。
# Celery 软/硬超时是整个任务的限制，与设计稿的工具调用预算处于不同层。
@celery.task(name='hotel.analyze',soft_time_limit=240,time_limit=270)
def analyze(id):
    with Session.begin() as s: b=claim(s,id)
    if not b: return
    try: result=calculate(b)
    except Exception as e:
        # 持久化异常类型交给 finish 决定重试或终止，避免把异常详情写进任务载荷。
        with Session.begin() as s: finish(s,id,b['claim_token'],error=type(e).__name__)
    else:
        with Session.begin() as s: finish(s,id,b['claim_token'],result=result)

def dispatch_once():
    # Outbox is committed together with the task. Broker delivery is at least once.
    with Session.begin() as s:
        # 多个 dispatcher 可跳过对方已锁定的 Outbox 行。投递与数据库提交可能部分成功，
        # 因此仍需 claim 去重。sent_at 限制重复发送频率，租约到期后可重新投递。
        for event in s.scalars(select(MODELS['outbox']).with_for_update(skip_locked=True)):
            e=body(event); task=s.get(MODELS['task'],e['task_id'])
            if not task: continue
            b=body(task); now=time.time()
            if b['status'] in ('succeeded','failed','cancelled'):
                e['status']='closed'; event.body=encode(e); continue
            if due(b,now) and now-e.get('sent_at',0)>=30:
                analyze.delay(task.id)
                e.update(status='sent',sent_at=now); event.body=encode(e)

def dispatch():
    import logging
    while True:
        try: dispatch_once()
        except Exception: logging.exception('dispatch failed; will retry')
        time.sleep(5)
if __name__=='__main__': dispatch()
