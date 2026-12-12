from flask import Blueprint, current_app, g, jsonify, request

from config import Config
from services.prediction_service import PredictionService

prediction_bp = Blueprint('prediction', __name__, url_prefix='/api/prediction')
service = PredictionService()

@prediction_bp.get('/models')
def models():
    return jsonify(models=Config.SUPPORTED_MODELS)

@prediction_bp.post('/train')
def train():
    payload = request.get_json(silent=True)
    required = {
        'model_type', 'features', 'target', 'date_column',
        'feature_timestamp', 'label_timestamp',
    }
    if not isinstance(payload, dict) or not required.issubset(payload):
        return jsonify(error='Required: model_type, features, target, timestamps, and data or dataset_id'), 400
    try:
        if ('data' in payload) == ('dataset_id' in payload):
            raise ValueError('Provide exactly one of data or dataset_id')
        if 'dataset_id' in payload:
            data = current_app.extensions['dataset_service'].records(
                payload['dataset_id'],
                owner_id=g.user['id'],
                admin=g.user['role'] == 'admin',
            )
        else:
            data = payload['data']
        result = service.train_model(
            payload['model_type'],
            data,
            payload['features'],
            payload['target'],
            payload.get('parameters'),
            payload['date_column'],
            payload['feature_timestamp'],
            payload['label_timestamp'],
        )
        return jsonify(data=result), 201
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
        return jsonify(data=service.predict(payload['model_id'], payload['data']))
    except FileNotFoundError:
        return jsonify(error='Model not found'), 404
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400
