from sqlalchemy import create_engine, insert

from platform_core.database import metadata, territories, user_territories
from platform_core.repository import procedure_scopes


def test_procedure_scopes_never_return_a_null_or_global_scope():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        territory_a = connection.execute(
            insert(territories).values(name='Synthetic A'),
        ).inserted_primary_key[0]
        territory_b = connection.execute(
            insert(territories).values(name='Synthetic B'),
        ).inserted_primary_key[0]
        connection.execute(insert(user_territories).values(
            user_id=20,
            territory_id=territory_a,
        ))

        assert procedure_scopes(connection, {'id': 30, 'role': 'sales_rep'}) == [(0, 30)]
        assert procedure_scopes(
            connection,
            {'id': 20, 'role': 'territory_manager'},
        ) == [(territory_a, 0)]
        assert procedure_scopes(
            connection,
            {'id': 40, 'role': 'analyst'},
        ) == [(territory_a, 0), (territory_b, 0)]
