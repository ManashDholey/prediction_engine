from alembic import op

from platform_core.database import RETURN_TABLES, metadata
from platform_core.repository import PROCEDURES

revision = '0003_returns'
down_revision = '0002'
branch_labels = None
depends_on = None


def _run_procedures(bind, filename):
    from pathlib import Path

    sql = Path(filename).read_text(encoding='utf-8')
    sql = sql.replace('DELIMITER //', '').replace('DELIMITER ;', '')
    for statement in sql.split('//'):
        if statement.strip():
            bind.exec_driver_sql(statement.strip())


def _replace_procedures(bind, filename):
    for name in PROCEDURES:
        bind.exec_driver_sql('DROP PROCEDURE IF EXISTS ' + name)
    _run_procedures(bind, filename)


def upgrade():
    bind = op.get_bind()
    metadata.create_all(bind, tables=RETURN_TABLES)
    if bind.dialect.name == 'mysql':
        _replace_procedures(bind, 'sql/procedures/analytics.sql')


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == 'mysql':
        _replace_procedures(bind, 'sql/procedures/analytics_legacy.sql')
    metadata.drop_all(bind, tables=RETURN_TABLES)
