from sqlalchemy import create_engine, inspect

from platform_core.database import metadata


def test_schema():
    engine=create_engine('sqlite://')
    metadata.create_all(engine)
    inspector = inspect(engine)
    assert len(inspector.get_table_names()) == 40
    assert inspect(engine).get_foreign_keys('orders')
    assert inspector.get_foreign_keys('datasets')
    assert inspect(engine).get_foreign_keys('sales_returns')
    assert {
        tuple(constraint['column_names'])
        for constraint in inspector.get_unique_constraints('sales_returns')
    } == {('external_id', 'product_id')}
    assert {
        tuple(constraint['column_names'])
        for constraint in inspector.get_unique_constraints('priority_entries')
    } == {('customer_id', 'as_of_date')}
    assert inspector.get_foreign_keys('priority_status_history')
