from flask import Flask, g
from sqlalchemy import create_engine, insert, select

from platform_core.database import (
    audit_logs,
    customers,
    disabled_users,
    metadata,
    roles,
    territories,
    user_territories,
    users,
)
from platform_core.security import bp as auth_bp
from platform_core.security import identity
from routes.admin import assignments_bp
from routes.admin import bp as admin_bp


def test_admin_can_assign_territories_reassign_customers_and_disable_users():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        role_ids = {
            name: connection.execute(
                insert(roles).values(name=name),
            ).inserted_primary_key[0]
            for name in ('admin', 'territory_manager', 'sales_rep')
        }
        admin_id = connection.execute(
            insert(users).values(
                email='admin@example.invalid',
                password_hash='unused-test-hash',
                role_id=role_ids['admin'],
            ),
        ).inserted_primary_key[0]
        manager_id = connection.execute(
            insert(users).values(
                email='manager@example.invalid',
                password_hash='unused-test-hash',
                role_id=role_ids['territory_manager'],
            ),
        ).inserted_primary_key[0]
        rep_ids = [
            connection.execute(
                insert(users).values(
                    email=f'rep-{number}@example.invalid',
                    password_hash='unused-test-hash',
                    role_id=role_ids['sales_rep'],
                ),
            ).inserted_primary_key[0]
            for number in (1, 2)
        ]
        territory_ids = [
            connection.execute(
                insert(territories).values(name=f'Synthetic {name}'),
            ).inserted_primary_key[0]
            for name in ('A', 'B')
        ]
        customer_id = connection.execute(
            insert(customers).values(
                name='Synthetic customer',
                territory_id=territory_ids[0],
                sales_rep_id=rep_ids[0],
            ),
        ).inserted_primary_key[0]

    app = Flask(__name__)
    app.config['JWT_SECRET'] = 'synthetic-only-secret-with-32-characters'
    app.extensions['database'] = database
    app.register_blueprint(admin_bp)
    app.register_blueprint(assignments_bp)
    app.register_blueprint(auth_bp)

    @app.before_request
    def set_synthetic_admin():
        g.user = {'id': admin_id, 'role': 'admin'}

    client = app.test_client()
    territory_response = client.put(
        f'/api/v1/users/{manager_id}/territories',
        json={'territory_ids': territory_ids},
    )
    assignment_response = client.put(
        f'/api/v1/admin/customers/{customer_id}/assignment',
        json={
            'territory_id': territory_ids[1],
            'sales_rep_id': rep_ids[1],
        },
    )
    disabled_response = client.patch(
        f'/api/v1/users/{rep_ids[0]}/status',
        json={'active': False},
    )
    disabled_login = client.post(
        '/api/v1/auth/login',
        json={
            'email': 'rep-1@example.invalid',
            'password': 'unused-test-hash',
        },
    )

    with database.connect() as connection:
        manager_territories = connection.execute(
            select(user_territories.c.territory_id)
            .where(user_territories.c.user_id == manager_id)
            .order_by(user_territories.c.territory_id),
        ).scalars().all()
        customer = connection.execute(
            select(customers.c.territory_id, customers.c.sales_rep_id)
            .where(customers.c.id == customer_id),
        ).one()
        disabled = connection.execute(
            select(disabled_users.c.user_id)
            .where(disabled_users.c.user_id == rep_ids[0]),
        ).scalar_one()
        log_count = connection.execute(
            select(audit_logs.c.id).where(
                audit_logs.c.action.in_(
                    (
                        'user.territories.assign',
                        'customer.assignment.update',
                        'user.disable',
                    ),
                ),
            ),
        ).all()
        disabled_identity = identity(connection, rep_ids[0])

    assert territory_response.status_code == 200
    assert manager_territories == territory_ids
    assert assignment_response.status_code == 200
    assert tuple(customer) == (territory_ids[1], rep_ids[1])
    assert disabled_response.status_code == 200
    assert disabled_login.status_code == 401
    assert disabled == rep_ids[0]
    assert disabled_identity is None
    assert len(log_count) == 3
