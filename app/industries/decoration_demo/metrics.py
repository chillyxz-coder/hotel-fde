from decimal import Decimal as D
class DecorationPlugin:
    key='decoration'; contract=1
    def compute(self, rows):
        a,b,c,d=(D(str(rows[k])) for k in ('revenue','actual','remaining','budget'))
        return dict(EAC=b+c,overrun=b+c-d,profit=a-b-c)
