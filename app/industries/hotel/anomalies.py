from datetime import date,timedelta
from decimal import Decimal
from statistics import median

def detect(rows,start,end):
    """Compare against up to eight previous matching weekdays; never impute missing data."""
    daily={date.fromisoformat(r['business_date']):Decimal(r['room_revenue']) for r in rows['daily_rooms']}
    result=[]
    for day,value in sorted(daily.items()):
        if not start<=day.isoformat()<=end: continue
        # 用最近八周内同一星期几的已有数据，减少工作日与周末客流差异造成的误报。
        samples=[daily[d] for i in range(1,9) if (d:=day-timedelta(weeks=i)) in daily]
        if len(samples)<4: continue
        baseline=median(samples); delta=value-baseline
        # 有非零基线时同时要求绝对差额和相对差额达标。基线为零时只比较绝对差额。
        if abs(delta)>=500 and (not baseline or abs(delta)/abs(baseline)>=Decimal('.2')):
            result.append({'id':f'{day}:revenue:v1','date':str(day),'metric':'revenue','value':str(value),'baseline':str(baseline),'delta':str(delta),'samples':len(samples)})
    return result
