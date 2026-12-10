from alembic import op

from platform_core.database import TOKEN_REVOCATION_TABLES, metadata

revision = '0004_token_revocation'
down_revision = '0003_returns'
branch_labels = None
depends_on = None


def upgrade():
    metadata.create_all(op.get_bind(), tables=TOKEN_REVOCATION_TABLES)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=TOKEN_REVOCATION_TABLES)
