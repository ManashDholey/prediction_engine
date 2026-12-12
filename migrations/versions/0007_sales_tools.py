from alembic import op

from platform_core.database import SALES_TOOLS_TABLES, metadata

revision = "0007_sales_tools"
down_revision = "0006_priority_list"
branch_labels = None
depends_on = None


def upgrade():
    metadata.create_all(op.get_bind(), tables=SALES_TOOLS_TABLES)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=SALES_TOOLS_TABLES)
