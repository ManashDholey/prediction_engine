from flask import Blueprint, request, jsonify
from services.dataset_service import DatasetService
from functools import wraps

bp = Blueprint('datasets', __name__, url_prefix='/api/datasets')
service = DatasetService()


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
    return jsonify(service.upload(request.files['file'])), 201


@bp.get('')
@handle_errors
def datasets():
    return jsonify(datasets=service.list())


@bp.get('/<dataset_id>/preview')
@handle_errors
def preview(dataset_id):
    return jsonify(service.preview(dataset_id, int(request.args.get('offset', 0)), int(request.args.get('limit', 20))))


@bp.get('/<dataset_id>/columns')
@handle_errors
def columns(dataset_id):
    return jsonify(columns=service.columns(dataset_id))


@bp.get('/<dataset_id>/statistics')
@handle_errors
def statistics(dataset_id):
    return jsonify(service.statistics(dataset_id))


@bp.delete('/<dataset_id>')
@handle_errors
def delete(dataset_id):
    service.delete(dataset_id)
    return '', 204
