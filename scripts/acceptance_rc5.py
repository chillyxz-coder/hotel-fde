"""Run after compose up: actual HTTP integration smoke, fails on any assertion."""
import os,httpx,uuid
base=os.getenv('BASE_URL','http://localhost:8080')+'/api/v1'
def call(method,path,**kw):
    r=httpx.request(method,base+path,timeout=30,**kw); r.raise_for_status(); return r.json()
token=call('POST','/auth/login',json={'username':'admin','password':os.getenv('DEMO_PASSWORD','DemoPass123!')})['token']; headers={'Authorization':'Bearer '+token}
for source,field in [('hotel','revenue'),('decoration','cost')]:
    id=call('POST','/streams',headers=headers,json={'name':source+'-'+uuid.uuid4().hex,'source':source,'mapping':{'amount':field},'rules':[{'field':'amount','kind':'nonnegative'}]})['id']
    for _ in range(2): result=call('POST',f'/streams/{id}/pull',headers=headers)
    assert result['extracted']==4 and result['published']==0
    call('POST',f'/streams/{id}/publish',headers=headers,json={'through':4})
    result=call('GET',f'/streams/{id}',headers=headers)
    assert result['published']==4
    if source=='decoration': assert result['records']=={'P1':{'amount':170000}}
    print('PASS',source)
