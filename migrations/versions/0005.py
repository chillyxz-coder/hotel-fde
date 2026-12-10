from alembic import op
from sqlalchemy import select
from app.store import MODELS,ScopeLock
from app.platform_core.relational import BusinessIdentity,project
revision='0005'
down_revision='0004'
branch_labels=None
depends_on=None
def upgrade():
    c=op.get_bind(); BusinessIdentity.__table__.create(c,checkfirst=True)
    for kind,model in MODELS.items():
        for row in c.execute(select(model.__table__)).mappings():
            t=ScopeLock.__table__; key=dict(tenant=row['tenant'],scope=row['scope'])
            if not c.execute(select(t).where(t.c.tenant==key['tenant'],t.c.scope==key['scope'])).first(): c.execute(t.insert().values(**key))
            project(c,kind,row)
def downgrade(): raise RuntimeError('Restore backup instead')
