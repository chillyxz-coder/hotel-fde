"""对运行中的 Compose 环境执行冒烟测试；失败即非零退出。"""
import httpx,os,time,json
base=os.getenv('BASE_URL','http://localhost:8080')+'/api/v1'
c=httpx.Client(base_url=base,timeout=120)
def login(name):
    r=c.post('/auth/login',json={'username':name,'password':os.getenv('DEMO_PASSWORD','DemoPass123!')});r.raise_for_status();c.headers['Authorization']='Bearer '+r.json()['token']
def call(method,path,**kw):
    r=c.request(method,path,**kw);r.raise_for_status();return r.json()
login('finance')
for k in ['daily_rooms','channel_daily','expenses']:
    b=call('POST','/hotels/hotel-a/sync/'+k);call('POST','/imports/'+b['id']+'/confirm',json={'replace':True})
m=call('GET','/hotels/hotel-a/metrics',params={'start':'2026-11-01','end':'2026-11-30'});assert m['quality']
t=call('POST','/hotels/hotel-a/analyses',headers={'Idempotency-Key':str(time.time())},json=dict(start='2026-11-01',end='2026-11-30',baseline_start='2026-10-01',baseline_end='2026-10-30'))
for _ in range(60):
    t=call('GET','/analyses/'+t['id'])
    if t['status'] in ('succeeded','failed'):break
    time.sleep(2)
assert t['status']=='succeeded',t
r=call('GET','/reports/'+t['report_id']);assert r['bridge'] is not None
login('other');assert c.get('/reports/'+t['report_id']).status_code==404
print(json.dumps({'smoke':'PASS','metrics':m,'report':r},ensure_ascii=False,indent=2))
