from alembic import op

from platform_core.database import DISABLED_USER_TABLES, metadata

revision = '0005_disabled_users'
down_revision = '0004_token_revocation'
branch_labels = None
depends_on = None


def upgrade():
    metadata.create_all(op.get_bind(), tables=DISABLED_USER_TABLES)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=DISABLED_USER_TABLES)
