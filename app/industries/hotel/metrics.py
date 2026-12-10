from decimal import Decimal as D

# 使用 Decimal 汇总金额及数量，分母为零时统一返回 None，保留指标缺失的语义。
def total(rows, key): return sum((D(str(r[key])) for r in rows), D(0))
def ratio(a,b): return a/b if b else None
class HotelPlugin:
    key='hotel'; contract=1
    def compute(self, rows):
        rooms, channels, expenses = (rows.get(k,[]) for k in ('daily_rooms','channel_daily','expenses'))
        # 先汇总可售间夜、已售间夜和客房收入，再算 OCC、ADR、RevPAR，避免简单平均每日比率。
        n,q,r=(total(rooms,k) for k in ('sellable_rooms','sold_rooms','room_revenue'))
        costs={k:total(channels,k) for k in ('commission','marketing_cost','refund_adjustment')}
        for k in ('labor','energy','procurement','rent','other'):
            costs[k]=total([x for x in expenses if x['category']==k],'amount')
        # 三类数据需覆盖相同营业日，且每日客房表与渠道表的销量、收入合计一致。
        # 对账条件决定是否生成利润代理值，并影响上游分析能否生成利润桥。
        dates={x['business_date'] for x in rooms}
        quality=bool(dates) and dates=={x['business_date'] for x in channels} and dates=={x['business_date'] for x in expenses}
        for day in dates:
            a=[x for x in rooms if x['business_date']==day]; b=[x for x in channels if x['business_date']==day]
            quality=quality and all(total(a,k)==total(b,k) for k in ('sold_rooms','room_revenue'))
        p=r-sum(costs.values()) if quality else None
        return dict(OCC=ratio(q,n),ADR=ratio(r,q),RevPAR=ratio(r,n),revenue=r,profit=p,quality=quality,costs=costs,profit_per_room=ratio(p,n) if p is not None else None)

def bridge(before,after):
    if not before['quality'] or not after['quality']: raise ValueError('unreconciled data')
    # 收入增长对利润为正，成本增长对利润为负，所以两类差值方向相反。
    # 桥接项的和解释会计差额，因果归因需要额外分析。
    parts={'revenue':after['revenue']-before['revenue']}
    parts.update({k:before['costs'][k]-after['costs'][k] for k in before['costs']})
    return {'parts':parts,'delta':sum(parts.values())}
