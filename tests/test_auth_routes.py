from flask import Flask
from sqlalchemy import create_engine, insert

from platform_core.database import metadata, roles, users
from platform_core.security import bp, hash_password, protect


def test_logout_revokes_the_current_access_token():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        role_id = connection.execute(
            insert(roles).values(name='sales_rep'),
        ).inserted_primary_key[0]
        connection.execute(
            insert(users).values(
                email='rep@example.invalid',
                password_hash=hash_password('synthetic-password-value'),
                role_id=role_id,
            ),
        )

    app = Flask(__name__)
    app.config['JWT_SECRET'] = 'synthetic-only-secret-with-32-characters'
    app.extensions['database'] = database
    app.register_blueprint(bp)
    app.before_request(protect)
    client = app.test_client()

    login = client.post(
        '/api/v1/auth/login',
        json={
            'email': 'rep@example.invalid',
            'password': 'synthetic-password-value',
        },
    )
    tokens = login.json['data']
    headers = {'Authorization': f"Bearer {tokens['access_token']}"}

    logout = client.post(
        '/api/v1/auth/logout',
        json={'refresh_token': tokens['refresh_token']},
        headers=headers,
    )
    after_logout = client.get('/api/v1/auth/me', headers=headers)

    assert login.status_code == 200
    assert logout.status_code == 204
    assert after_logout.status_code == 401
