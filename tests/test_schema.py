from sqlalchemy import create_engine, inspect
from platform_core.database import metadata

def test_schema():
    engine=create_engine('sqlite://')
    metadata.create_all(engine)
    assert len(inspect(engine).get_table_names()) == 24
    assert inspect(engine).get_foreign_keys('orders')
