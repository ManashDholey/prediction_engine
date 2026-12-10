from pathlib import Path

from alembic import op

from platform_core.database import CORE_TABLES, metadata

revision='0001'
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    bind=op.get_bind(); metadata.create_all(bind, tables=CORE_TABLES)
    if bind.dialect.name=='mysql':
        sql=Path('sql/procedures/analytics_legacy.sql').read_text().replace('DELIMITER //','').replace('DELIMITER ;','')
        for statement in sql.split('//'):
            if statement.strip(): bind.exec_driver_sql(statement.strip())
def downgrade():
    bind=op.get_bind()
    if bind.dialect.name=='mysql':
        from platform_core.repository import PROCEDURES
        for name in PROCEDURES: bind.exec_driver_sql('DROP PROCEDURE IF EXISTS '+name)
    metadata.drop_all(bind, tables=CORE_TABLES)
