from flask import Blueprint, request, jsonify
from config import Config
from services.dataset_service import DatasetService
datasets = DatasetService()
from services.prediction_service import PredictionService

prediction_bp = Blueprint('prediction', __name__, url_prefix='/api/prediction')
service = PredictionService()

@prediction_bp.get('/models')
def models():
    return jsonify(models=Config.SUPPORTED_MODELS)

@prediction_bp.post('/train')
def train():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not {'model_type', 'features', 'target'}.issubset(payload):
        return jsonify(error='Required: model_type, features, target, and data or dataset_id'), 400
    try:
        if ('data' in payload) == ('dataset_id' in payload):
            raise ValueError('Provide exactly one of data or dataset_id')
        data = datasets.records(payload['dataset_id']) if 'dataset_id' in payload else payload['data']
        return jsonify(service.train_model(payload['model_type'], data, payload['features'], payload['target'], payload.get('parameters'))), 201
    except FileNotFoundError:
        return jsonify(error='Dataset not found'), 404
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400

@prediction_bp.post('/predict')
def predict():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not {'model_id', 'data'}.issubset(payload):
        return jsonify(error='Required: model_id, data'), 400
    try:
        return jsonify(service.predict(payload['model_id'], payload['data']))
    except FileNotFoundError:
        return jsonify(error='Model not found'), 404
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400
