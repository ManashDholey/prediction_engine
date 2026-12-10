from flask import Flask, g

from routes.integrations import bp as integrations_bp
from routes.intelligence import bp as intelligence_bp


def test_unhashable_enum_values_return_bad_request():
    app = Flask(__name__)
    app.register_blueprint(integrations_bp)
    app.register_blueprint(intelligence_bp)

    @app.before_request
    def set_synthetic_admin():
        g.user = {'id': 1, 'role': 'admin'}

    client = app.test_client()
    status = client.patch(
        '/api/v1/opportunities/1',
        json={'status': []},
    )
    kind = client.post(
        '/api/v1/data-sources',
        json={'name': 'synthetic', 'kind': []},
    )

    assert status.status_code == 400
    assert kind.status_code == 400
