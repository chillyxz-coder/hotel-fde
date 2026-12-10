from fastapi import FastAPI
from datetime import date,timedelta
app=FastAPI()
@app.get('/v1/{kind}')
def dataset(kind:str,cursor:int=0):
    rows=[]
    for i in range(365):
        d=str(date(2026,1,1)+timedelta(days=i)); q=70+i%15; rev=q*300
        if kind=='daily_rooms': rows.append(dict(business_date=d,sellable_rooms=100,sold_rooms=q,room_revenue=rev))
        elif kind=='channel_daily': rows.append(dict(business_date=d,channel_code='OTA',sold_rooms=q,room_revenue=rev,commission=rev*(15 if i<300 else 20)//100,marketing_cost=0,refund_adjustment=0))
    return {'records':rows[cursor:100+cursor],'next_cursor':cursor+100 if cursor+100<len(rows) else None}

@app.get('/events')
def events(after:int=0):
    data=[{'seq':i,'key':str(i),'op':'upsert','data':{'revenue':i*300,'rooms':i}} for i in range(1,6)]
    return {'events':[x for x in data if x['seq']>after][:2]}

@app.get('/canonical-events')
def canonical_events(after:int=0):
    rows=[{'seq':1,'key':'["2026-11-01"]','op':'upsert','data':dict(business_date='2026-11-01',sellable_rooms=100,sold_rooms=80,room_revenue=24000)}, {'seq':2,'key':'["2026-11-01"]','op':'upsert','data':dict(business_date='2026-11-01',sellable_rooms=100,sold_rooms=90,room_revenue=27000)}, {'seq':3,'key':'["2026-11-01"]','op':'delete','data':{}}]
    return {'events':[r for r in rows if r['seq']>after][:1]}
