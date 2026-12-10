from alembic import op
from app.store import Base,Record,MODELS
from sqlalchemy import select
revision='0001'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    conn=op.get_bind()
    Base.metadata.create_all(conn)
    for row in conn.execute(select(Record.__table__)).mappings():
        model=MODELS.get(row['kind'])
        if model is None: continue
        table=model.__table__
        if not conn.execute(select(table.c.id).where(table.c.id==row['id'])).first():
            conn.execute(table.insert().values(**{k:row[k] for k in ('id','tenant','scope','body','version')}))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; restore a backup instead')
