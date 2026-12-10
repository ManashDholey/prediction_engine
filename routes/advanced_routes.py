import uuid

from flask import Blueprint, abort, current_app, g, jsonify

from services.advanced_service import AdvancedService
from utils.http import json_object

bp=Blueprint('advanced',__name__,url_prefix='/api/v1')


def service() -> AdvancedService:
    return current_app.extensions['advanced_service']


@bp.errorhandler(ValueError)
@bp.errorhandler(TypeError)
@bp.errorhandler(KeyError)
def invalid(e): return jsonify(error=str(e)),400
@bp.errorhandler(FileNotFoundError)
def missing(e): return jsonify(error=str(e)),404
@bp.post('/models/train')
def train():
    p=json_object()
    async_mode=p.pop('async',True)
    if not isinstance(async_mode, bool):
        abort(400, description='async must be a boolean')
    if 'dataset_id' in p:
        dataset_id = p.pop('dataset_id')
        p['data'] = current_app.extensions['dataset_service'].records(
            dataset_id,
            owner_id=g.user['id'],
            admin=g.user['role'] == 'admin',
        )
    if async_mode:
        from kombu.exceptions import OperationalError
        from redis.exceptions import RedisError

        from platform_core.tasks import train as task

        job_id = str(uuid.uuid4())
        service().create_job(job_id)
        try:
            task.apply_async(args=[p], task_id=job_id)
        except (OperationalError, RedisError, ImportError) as error:
            service().update_job(job_id, 'failed', {'error': 'Training queue unavailable'})
            raise RuntimeError('Training queue unavailable') from error
        return jsonify(data={'job_id':job_id,'status':'queued'}),202
    return jsonify(data=service().train(**p)),201
@bp.get('/models')
def models(): return jsonify(data=service().list())
@bp.get('/models/<id>/metrics')
def metrics(id): return jsonify(data=service().get(id))
@bp.post('/models/<id>/activate')
def activate(id): return jsonify(data=service().activate(id))
@bp.get('/models/jobs/<id>')
def job(id):
    return jsonify(data=service().job(id))
@bp.post('/predictions')
def predict():
    p=json_object()
    if not isinstance(p.get('model_id'), str) or not isinstance(p.get('data'), list):
        abort(400, description='model_id and data are required')
    return jsonify(data=service().predict(p['model_id'],p['data']))
@bp.get('/predictions/<id>')
def history(id): return jsonify(data=service().history(id))
