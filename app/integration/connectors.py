import csv,io
from decimal import Decimal
from datetime import date
import httpx
FIELDS={'daily_rooms':'business_date sellable_rooms sold_rooms room_revenue','channel_daily':'business_date channel_code sold_rooms room_revenue commission marketing_cost refund_adjustment','expenses':'business_date category amount source_ref'}
KEYS={'daily_rooms':['business_date'],'channel_daily':['business_date','channel_code'],'expenses':['business_date','source_ref']}
def parse(data,name):
    if name.endswith('.xlsx'):
        from openpyxl import load_workbook
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist())>100_000_000: raise ValueError('expanded file too large')
        w=load_workbook(io.BytesIO(data),read_only=True,data_only=False); it=w.active.values; headers=next(it); return [dict(zip(headers,r)) for r in it]
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def validate(kind,rows):
    fields=FIELDS[kind].split(); result=[]; errors=[]; seen=set()
    for i,row in enumerate(rows,2):
        try:
            r={k:str(row[k]).strip() for k in fields if row.get(k) is not None}
            if len(r)!=len(fields) or any(not v or v.startswith('=') for v in r.values()): raise ValueError('missing or formula')
            date.fromisoformat(r['business_date'])
            for k in fields:
                if k not in ('business_date','channel_code','category','source_ref'):
                    v=Decimal(r[k]);
                    if not v.is_finite() or v<0 or v>=Decimal('100000000000000') or v!=v.quantize(Decimal('0.0001')): raise ValueError('numeric range')
                    r[k]=format(v.normalize(),'f')
                    if k in ('sold_rooms','sellable_rooms'): assert v==int(v)
            if kind=='daily_rooms': assert Decimal(r['sold_rooms'])<=Decimal(r['sellable_rooms'])
            if kind=='expenses': assert r['category'] in ('labor','energy','procurement','rent','other')
            key=tuple(r[k] for k in KEYS[kind]); assert key not in seen; seen.add(key); result.append(r)
        except Exception: errors.append({'row':i,'error':'invalid, missing or duplicate field'})
    return result,errors
class RestConnector:
    # 固定服务地址，不接受用户提供 URL，避免 SSRF。
    def fetch(self,kind):
        if kind not in ('daily_rooms','channel_daily'): raise ValueError('dataset denied')
        rows=[]; cursor=0
        with httpx.Client(timeout=10,follow_redirects=False) as client:
            for _ in range(1000):
                r=client.get('http://mock-pms:8090/v1/'+kind,params={'cursor':cursor}); r.raise_for_status(); p=r.json(); rows.extend(p['records'])
                if len(rows)>100000: raise ValueError('row limit')
                if p['next_cursor'] is None: return rows
                cursor=p['next_cursor']
        raise ValueError('page limit')
class MySQLConnector:
    def fetch(self,kind):
        import os
        from sqlalchemy import create_engine,text
        if kind!='expenses': raise ValueError('dataset denied')
        e=create_engine(os.environ['FINANCE_URL']);
        try:
            with e.connect() as c: return [dict(r) for r in c.execute(text('SELECT business_date,category,amount,source_ref FROM v_expenses LIMIT 100001')).mappings()]
        finally: e.dispose()
