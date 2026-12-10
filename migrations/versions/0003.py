from alembic import op
import sqlalchemy as sa
revision='0003'
down_revision='0002'
branch_labels=None
depends_on=None
def upgrade():
    # Fresh installs may already contain these columns via earlier metadata migrations.
    for table, columns in [('integration_connectors',[sa.Column('lease_token',sa.String(36)),sa.Column('lease_until',sa.DateTime())]),('integration_runs',[sa.Column('entity_snapshot',sa.Text())])]:
        existing={c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}
        for col in columns:
            if col.name not in existing: op.add_column(table,col)
def downgrade(): raise RuntimeError('Restore backup instead')
