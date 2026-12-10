from flask import Blueprint, jsonify, request
from services.advanced_service import AdvancedService
from services.dataset_service import DatasetService
bp=Blueprint('advanced',__name__,url_prefix='/api/v1')
service=AdvancedService()
@bp.errorhandler(ValueError)
@bp.errorhandler(TypeError)
@bp.errorhandler(KeyError)
def invalid(e): return jsonify(error=str(e)),400
@bp.errorhandler(FileNotFoundError)
def missing(e): return jsonify(error=str(e)),404
@bp.post('/models/train')
def train():
    p=request.get_json(); async_mode=p.pop('async',True)
    if 'dataset_id' in p: p['data']=DatasetService().records(p.pop('dataset_id'))
    if async_mode:
        from platform_core.tasks import train as task
        return jsonify(job_id=task.delay(p).id,status='queued'),202
    return jsonify(service.train(**p)),201
@bp.get('/models')
def models(): return jsonify(service.list())
@bp.get('/models/<id>/metrics')
def metrics(id): return jsonify(service.get(id))
@bp.post('/models/<id>/activate')
def activate(id): return jsonify(service.activate(id))
@bp.get('/models/jobs/<id>')
def job(id):
    from platform_core.tasks import celery
    result=celery.AsyncResult(id)
    return jsonify(job_id=id,status=result.state,result=result.result if result.successful() else None)
@bp.post('/predictions')
def predict():
    p=request.get_json(); return jsonify(service.predict(p['model_id'],p['data']))
@bp.get('/predictions/<id>')
def history(id): return jsonify(service.history(id))
