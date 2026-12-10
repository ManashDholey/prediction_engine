from pathlib import Path

from alembic import op
from sqlalchemy import inspect

from platform_core.database import EXTENSION_TABLES, RETURN_TABLES, metadata
from platform_core.repository import PROCEDURES

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def _run_procedures(bind, filename):
    sql = Path(filename).read_text(encoding='utf-8')
    sql = sql.replace('DELIMITER //', '').replace('DELIMITER ;', '')
    for statement in sql.split('//'):
        if statement.strip():
            bind.exec_driver_sql(statement.strip())


def _drop_procedures(bind):
    for name in PROCEDURES:
        bind.exec_driver_sql('DROP PROCEDURE IF EXISTS ' + name)


def upgrade():
    bind = op.get_bind()
    metadata.create_all(bind, tables=EXTENSION_TABLES)
    metadata.create_all(bind, tables=RETURN_TABLES)
    if bind.dialect.name == 'mysql':
        unique_constraints = inspect(bind).get_unique_constraints('order_items')
        if not any(
            set(constraint['column_names']) == {'order_id', 'product_id'}
            for constraint in unique_constraints
        ):
            op.create_unique_constraint(
                'uq_order_items_order_product',
                'order_items',
                ['order_id', 'product_id'],
            )
    if bind.dialect.name == 'mysql':
        _drop_procedures(bind)
        _run_procedures(bind, 'sql/procedures/analytics.sql')


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == 'mysql':
        _drop_procedures(bind)
        _run_procedures(bind, 'sql/procedures/analytics_legacy.sql')
        unique_constraints = inspect(bind).get_unique_constraints('order_items')
        for constraint in unique_constraints:
            if set(constraint['column_names']) == {'order_id', 'product_id'}:
                op.drop_constraint(
                    constraint['name'],
                    'order_items',
                    type_='unique',
                )
    metadata.drop_all(bind, tables=RETURN_TABLES)
    metadata.drop_all(bind, tables=EXTENSION_TABLES)
