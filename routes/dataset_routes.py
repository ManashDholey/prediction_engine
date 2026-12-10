from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request

bp = Blueprint('datasets', __name__, url_prefix='/api/v1/datasets')


def service():
    return current_app.extensions['dataset_service']


def dataset_access():
    return g.user['id'], g.user['role'] == 'admin'


def handle_errors(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except FileNotFoundError:
            return jsonify(error='Dataset not found'), 404
        except (ValueError, TypeError, UnicodeError, OSError) as exc:
            return jsonify(error=str(exc)), 400
    return wrapped


@bp.post('/upload')
@handle_errors
def upload():
    if 'file' not in request.files:
        return jsonify(error='Multipart field file is required'), 400
    owner_id, _ = dataset_access()
    return jsonify(data=service().upload(request.files['file'], owner_id)), 201


@bp.get('')
@handle_errors
def datasets():
    owner_id, admin = dataset_access()
    return jsonify(data=service().list(owner_id=owner_id, admin=admin))


@bp.get('/<dataset_id>/preview')
@handle_errors
def preview(dataset_id):
    owner_id, admin = dataset_access()
    return jsonify(data=service().preview(
        dataset_id,
        int(request.args.get('offset', 0)),
        int(request.args.get('limit', 20)),
        owner_id=owner_id,
        admin=admin,
    ))


@bp.get('/<dataset_id>/columns')
@handle_errors
def columns(dataset_id):
    owner_id, admin = dataset_access()
    return jsonify(data=service().columns(dataset_id, owner_id=owner_id, admin=admin))


@bp.get('/<dataset_id>/statistics')
@handle_errors
def statistics(dataset_id):
    owner_id, admin = dataset_access()
    return jsonify(data=service().statistics(dataset_id, owner_id=owner_id, admin=admin))


@bp.delete('/<dataset_id>')
@handle_errors
def delete(dataset_id):
    owner_id, admin = dataset_access()
    service().delete(dataset_id, owner_id=owner_id, admin=admin)
    return '', 204
