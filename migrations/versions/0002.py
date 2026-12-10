from alembic import op
from app.integration.models import Connector,EntityMap,Run,Fact
revision='0002'
down_revision='0001'
branch_labels=None
depends_on=None
def upgrade():
    for model in (Connector,EntityMap,Run,Fact): model.__table__.create(op.get_bind(),checkfirst=True)
    from app.integration.service import record_facts
    from app.store import MODELS,body
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    with Session(bind=op.get_bind()) as s:
        for r in s.scalars(select(MODELS['batch'])):
            b=body(r)
            if b.get('status') in ('confirmed','revoked'): record_facts(s,r,b)
        s.flush(); s.commit()
def downgrade(): raise RuntimeError('Restore backup instead')
