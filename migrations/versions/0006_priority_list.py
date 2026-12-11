from alembic import op
from sqlalchemy import insert

from platform_core.database import PRIORITY_TABLES, metadata, priority_lock

revision = "0006_priority_list"
down_revision = "0005_disabled_users"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    metadata.create_all(connection, tables=PRIORITY_TABLES)
    connection.execute(insert(priority_lock).values(id=1))


def downgrade():
    metadata.drop_all(op.get_bind(), tables=PRIORITY_TABLES)
