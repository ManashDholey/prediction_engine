import uuid

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import ElasticNet, Lasso

from config import Config
from services.model_artifacts import load_standalone, save_standalone
from services.model_parameters import validate_model_parameters
from utils.data_preprocessor import DataPreprocessor
from utils.model_evaluator import ModelEvaluator


class PredictionService:
    STATISTICAL_MODELS = frozenset({'ols', 'gls', 'glm'})

    def __init__(self):
        Config.MODEL_DIR.mkdir(parents=True, exist_ok=True)

    def train_ols(self, X, y, **parameters):
        return sm.OLS(np.asarray(y), sm.add_constant(X, has_constant='add')).fit(**parameters)

    def train_gls(self, X, y, **parameters):
        return sm.GLS(np.asarray(y), sm.add_constant(X, has_constant='add')).fit(**parameters)

    def train_glm(self, X, y, family='gaussian', **parameters):
        families = {'gaussian': sm.families.Gaussian(), 'binomial': sm.families.Binomial(), 'poisson': sm.families.Poisson(), 'gamma': sm.families.Gamma(link=sm.families.links.Log())}
        if family not in families:
            raise ValueError('Unsupported GLM family')
        if family == 'binomial' and not set(y).issubset({0, 1}):
            raise ValueError('Binomial GLM requires numeric 0/1 labels')
        if family == 'gamma' and np.any(np.asarray(y) <= 0):
            raise ValueError('Gamma GLM requires positive targets')
        if family == 'poisson' and (np.any(np.asarray(y) < 0) or np.any(np.asarray(y) % 1 != 0)):
            raise ValueError('Poisson GLM requires nonnegative integer targets')
        return sm.GLM(np.asarray(y), sm.add_constant(X, has_constant='add'), family=families[family]).fit(**parameters)

    def train_random_forest_regression(self, X, y, **parameters):
        defaults = {'n_estimators': 100, 'max_depth': 15, 'min_samples_split': 5, 'min_samples_leaf': 2, 'random_state': 42, 'n_jobs': 1}
        return RandomForestRegressor(**(defaults | parameters)).fit(X, y)

    def train_random_forest_classification(self, X, y, **parameters):
        defaults = {'n_estimators': 100, 'max_depth': 15, 'min_samples_split': 5, 'min_samples_leaf': 2, 'class_weight': 'balanced', 'random_state': 42, 'n_jobs': 1}
        return RandomForestClassifier(**(defaults | parameters)).fit(X, y)

    def train_lasso(self, X, y, **parameters):
        defaults = {'alpha': 0.1, 'max_iter': 10000, 'random_state': 42}
        return Lasso(**(defaults | parameters)).fit(X, y)

    def train_elastic_net(self, X, y, **parameters):
        defaults = {'alpha': 0.1, 'l1_ratio': 0.5, 'max_iter': 10000, 'random_state': 42}
        return ElasticNet(**(defaults | parameters)).fit(X, y)

    def train_model(
        self,
        model_type,
        data,
        features,
        target,
        parameters=None,
        date_column=None,
        feature_timestamp=None,
        label_timestamp=None,
    ):
        parameters = validate_model_parameters(model_type, parameters or {})
        if model_type not in Config.SUPPORTED_MODELS:
            raise ValueError('Unsupported model type')
        classification = model_type == 'random_forest_classification' or (model_type == 'glm' and parameters.get('family') == 'binomial')
        X_train, X_test, y_train, y_test, preprocessor = DataPreprocessor.prepare_data(
            data,
            features,
            target,
            classification,
            date_column,
            feature_timestamp,
            label_timestamp,
        )
        model = getattr(self, 'train_' + model_type)(X_train, y_train, **parameters)
        if model_type in self.STATISTICAL_MODELS:
            X_test = sm.add_constant(X_test, has_constant='add')
        predictions = model.predict(X_test)
        if model_type == 'glm' and classification:
            predictions = (np.asarray(predictions) >= 0.5).astype(int)
        metrics = ModelEvaluator.evaluate(y_test, predictions, classification)
        model_id = str(uuid.uuid4())
        artifact = {'model': model, 'model_type': model_type, 'preprocessor': preprocessor, 'features': features, 'target': target, 'parameters': parameters, 'classification': classification, 'metrics': metrics}
        save_standalone(Config.MODEL_DIR / f'{model_id}.joblib', artifact)
        return {'model_id': model_id, 'model_type': model_type, 'target': target, 'features': features, 'metrics': metrics, 'status': 'trained'}

    def predict(self, model_id, data):
        model_id = str(uuid.UUID(model_id))
        path = Config.MODEL_DIR / f'{model_id}.joblib'
        if not path.exists():
            raise FileNotFoundError('Model not found')
        artifact = load_standalone(path)
        model, model_type, features = artifact['model'], artifact['model_type'], artifact['features']
        df = pd.DataFrame(data)
        if not set(features).issubset(df.columns):
            raise ValueError('Missing features')
        X = artifact['preprocessor'].transform(df[features])
        if model_type in self.STATISTICAL_MODELS:
            X = sm.add_constant(X, has_constant='add')
        predictions = np.asarray(model.predict(X))
        response = {'model_id': model_id, 'model_type': model_type, 'predictions': predictions.tolist()}
        if model_type == 'random_forest_classification':
            response.update(probabilities=model.predict_proba(X).tolist(), classes=model.classes_.tolist())
        elif model_type == 'glm' and artifact['classification']:
            response.update(probabilities=predictions.tolist(), predictions=(predictions >= 0.5).astype(int).tolist())
        return response
