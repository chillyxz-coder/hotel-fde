from app.platform_core.registry import Registry
from app.platform_core.state import transition
from app.industries.hotel.metrics import HotelPlugin,bridge
from app.industries.decoration_demo.metrics import DecorationPlugin
from app.integration.connectors import validate
import pytest

def test_plugins():
    r=Registry();r.register(HotelPlugin());r.register(DecorationPlugin()); assert r.compute('decoration',dict(revenue=200000,actual=90000,remaining=80000,budget=140000))==dict(EAC=170000,overrun=30000,profit=30000)
    with pytest.raises(ValueError):r.register(HotelPlugin())
def test_metrics():
    d='2026-01-01'; rows={'daily_rooms':[dict(business_date=d,sellable_rooms=100,sold_rooms=70,room_revenue=21000)],'channel_daily':[dict(business_date=d,sold_rooms=70,room_revenue=21000,commission=1000,marketing_cost=0,refund_adjustment=0)],'expenses':[dict(business_date=d,category='labor',amount=5000)]}; m=HotelPlugin().compute(rows);assert float(m['OCC'])==.7 and m['ADR']==300 and m['RevPAR']==210 and m['profit']==15000
    rows['channel_daily']=[];assert HotelPlugin().compute(rows)['profit'] is None

def test_bridge():
    a=dict(quality=True,revenue=1000000,costs=dict(channel=120000,labor=250000,energy=80000,procurement=100000));b=dict(quality=True,revenue=1060000,costs=dict(channel=148000,labor=272000,energy=96000,procurement=112000));assert bridge(a,b)['delta']==-18000

def test_invalid():
    assert validate('daily_rooms',[dict(business_date='2026-01-01',sellable_rooms=1,sold_rooms=2,room_revenue=1)])[1]
def test_approval():
    a=dict(status='submitted',version=2,creator='a');
    with pytest.raises(ValueError):transition(a,'approve','a',2)
    assert transition(a,'approve','b',2)['status']=='approved'

def test_anomaly_weekday():
    from app.industries.hotel.anomalies import detect
    from datetime import date,timedelta
    rows={'daily_rooms':[{'business_date':str(date(2026,1,5)+timedelta(weeks=i)), 'room_revenue':1000 if i<5 else 2000} for i in range(6)]}
    result=detect(rows,'2026-02-09','2026-02-09')
    assert len(result)==1 and result[0]['baseline']=='1000'

def test_aggregate_tables():
    from app.store import Base,MODELS,add,body
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        r=add(s,'t','h','task',{'status':'queued'}); s.flush()
        assert body(r)['status']=='queued' and s.get(MODELS['report'],r.id) is None
