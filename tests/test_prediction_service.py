import numpy as np
import pandas as pd
import pytest

from config import Config
from services.prediction_service import PredictionService


@pytest.mark.parametrize(
    ('model_type', 'classification', 'parameters'),
    [
        ('ols', False, {}),
        ('gls', False, {}),
        ('glm', False, {}),
        ('glm', True, {'family': 'binomial'}),
        ('random_forest_regression', False, {'n_estimators': 10}),
        ('random_forest_classification', True, {'n_estimators': 10}),
        ('lasso', False, {}),
        ('elastic_net', False, {}),
    ],
)
def test_model_training_and_saved_prediction(
    tmp_path,
    monkeypatch,
    model_type,
    classification,
    parameters,
):
    monkeypatch.setattr(Config, 'MODEL_DIR', tmp_path)
    random = np.random.default_rng(42)
    count = 140
    dates = pd.date_range('2024-01-01', periods=count, freq='D')
    feature = random.normal(size=count)
    target = (
        random.binomial(1, 1 / (1 + np.exp(-feature)))
        if classification
        else 3 * feature + random.normal(scale=0.1, size=count)
    )
    data = pd.DataFrame(
        {
            'prediction_date': dates,
            'feature_available_at': dates,
            'label_available_at': dates + pd.Timedelta(days=1),
            'feature': feature,
            'target': target,
        },
    ).to_dict('records')

    service = PredictionService()
    trained = service.train_model(
        model_type,
        data,
        ['feature'],
        'target',
        parameters=parameters,
        date_column='prediction_date',
        feature_timestamp='feature_available_at',
        label_timestamp='label_available_at',
    )
    predictions = service.predict(
        trained['model_id'],
        [{'feature': -0.5}, {'feature': 0.5}],
    )

    assert trained['status'] == 'trained'
    assert trained['metrics']
    assert len(predictions['predictions']) == 2
    if classification:
        assert len(predictions['probabilities']) == 2
