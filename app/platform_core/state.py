TRANSITIONS={'draft':{'submit':'submitted'},'submitted':{'approve':'approved','reject':'rejected'},'approved':{'start':'in_progress'},'in_progress':{'complete':'completed'},'completed':{'evaluate':'evaluated'}}
# 调用方先校验角色并锁定行动记录。这里校验版本、防止自审，并根据状态表选择合法迁移。
# expected_version 用于识别页面持有的过期状态，成功后递增版本。
def transition(item, action, actor, version):
    if item['version']!=version: raise ValueError('version conflict')
    if action in ('approve','reject') and actor==item['creator']: raise ValueError('self approval forbidden')
    state=TRANSITIONS.get(item['status'],{}).get(action)
    if not state: raise ValueError('invalid transition')
    return {**item,'status':state,'version':version+1}
