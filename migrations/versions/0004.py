from alembic import op
from app.integration.incremental import Stream,Event
revision='0004'
down_revision='0003'
branch_labels=None
depends_on=None
def upgrade():
    for model in (Stream,Event): model.__table__.create(op.get_bind(),checkfirst=True)
def downgrade(): raise RuntimeError('Restore backup instead')
