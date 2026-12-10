from flask import Flask, g, request
from sqlalchemy import create_engine, insert, select

from platform_core.database import (
    customers,
    metadata,
    opportunities,
    roles,
    territories,
    user_territories,
    users,
)
from routes.business import bp
from routes.intelligence import bp as intelligence_bp
from routes.intelligence import persist_recommendations


def create_test_app(database):
    app = Flask(__name__)
    app.extensions['database'] = database
    app.register_blueprint(bp)

    @app.before_request
    def set_test_identity():
        g.user = {
            'id': int(request.headers['X-User-Id']),
            'role': request.headers['X-Role'],
        }

    return app


def test_customer_list_filters_and_sorts_without_crossing_rep_scope():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        role_id = connection.execute(
            insert(roles).values(name='sales_rep'),
        ).inserted_primary_key[0]
        rep_ids = [
            connection.execute(
                insert(users).values(
                    email=f'rep-{number}@example.invalid',
                    password_hash='unused-test-hash',
                    role_id=role_id,
                ),
            ).inserted_primary_key[0]
            for number in (1, 2)
        ]
        territory_a, territory_b = [
            connection.execute(
                insert(territories).values(name=name),
            ).inserted_primary_key[0]
            for name in ('Synthetic A', 'Synthetic B')
        ]
        manager_role_id = connection.execute(
            insert(roles).values(name='territory_manager'),
        ).inserted_primary_key[0]
        manager_id = connection.execute(
            insert(users).values(
                email='manager@example.invalid',
                password_hash='unused-test-hash',
                role_id=manager_role_id,
            ),
        ).inserted_primary_key[0]
        connection.execute(
            insert(user_territories).values(
                user_id=manager_id,
                territory_id=territory_a,
            ),
        ).inserted_primary_key[0]
        for name, rep_id, territory_id in (
            ('Alpha customer', rep_ids[0], territory_a),
            ('Zulu customer', rep_ids[0], territory_a),
            ('Other rep customer', rep_ids[1], territory_b),
        ):
            connection.execute(
                insert(customers).values(
                    name=name,
                    territory_id=territory_id,
                    sales_rep_id=rep_id,
                ),
            )

    client = create_test_app(database).test_client()
    headers = {'X-User-Id': str(rep_ids[0]), 'X-Role': 'sales_rep'}

    response = client.get(
        '/api/v1/customers?sort_by=name&sort_order=desc&limit=1',
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json['data'][0]['name'] == 'Zulu customer'

    response = client.get(
        f'/api/v1/customers?sales_rep_id={rep_ids[1]}',
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json['data'] == []

    manager_response = client.get(
        '/api/v1/customers',
        headers={'X-User-Id': str(manager_id), 'X-Role': 'territory_manager'},
    )
    assert [row['name'] for row in manager_response.json['data']] == [
        'Alpha customer',
        'Zulu customer',
    ]
    for role in ('admin', 'analyst'):
        response = client.get(
            '/api/v1/customers',
            headers={'X-User-Id': '999', 'X-Role': role},
        )
        assert len(response.json['data']) == 3

    assert client.get(
        '/api/v1/customers?limit=0',
        headers=headers,
    ).status_code == 400
    assert client.get(
        '/api/v1/customers?sort_by=password_hash',
        headers=headers,
    ).status_code == 400


def test_recommendations_have_stable_persisted_ids_and_status():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        customer_id = connection.execute(
            insert(customers).values(
                name='Synthetic customer',
                territory_id=1,
                sales_rep_id=1,
            ),
        ).inserted_primary_key[0]

    app = Flask(__name__)
    app.extensions['database'] = database
    app.register_blueprint(intelligence_bp)

    @app.before_request
    def set_admin_identity():
        g.user = {'id': 1, 'role': 'admin'}

    recommendation = {
        'customer_id': customer_id,
        'category_id': 3,
        'kind': 'cross_sell',
        'estimated_value': 25.0,
        'score': 50,
        'reasons': ['Synthetic rule'],
    }
    with app.app_context():
        persisted = persist_recommendations([recommendation.copy()])[0]

    response = app.test_client().patch(
        f"/api/v1/opportunities/{persisted['id']}",
        json={'status': 'won'},
    )
    with app.app_context():
        repeated = persist_recommendations([recommendation.copy()])[0]
    with database.connect() as connection:
        rows = connection.execute(
            select(opportunities),
        ).mappings().all()

    assert response.status_code == 200
    assert repeated['id'] == persisted['id']
    assert len(rows) == 1
    assert rows[0]['status'] == 'won'
    assert rows[0]['kind'] == 'cross_sell:3'
