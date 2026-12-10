from alembic import op
from app.integration.publication import Binding,Difference
revision='0006'
down_revision='0005'
branch_labels=None
depends_on=None
def upgrade():
    for model in (Binding,Difference): model.__table__.create(op.get_bind(),checkfirst=True)
def downgrade(): raise RuntimeError('Restore backup instead')
