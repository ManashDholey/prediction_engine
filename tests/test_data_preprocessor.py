import pandas as pd
import pytest

from utils.data_preprocessor import DataPreprocessor


def test_splits_on_distinct_dates_and_purges_late_labels():
    dates = pd.date_range('2025-01-01', periods=10)
    data = pd.DataFrame({
        'prediction_at': dates,
        'feature_at': dates,
        'label_at': dates,
        'feature': range(10),
        'target': range(10),
    }).to_dict('records')

    data[6]['label_at'] = dates[-1]
    _, _, train_y, test_y, _ = DataPreprocessor.prepare_data(
        data,
        ['feature'],
        'target',
        date_column='prediction_at',
        feature_timestamp='feature_at',
        label_timestamp='label_at',
    )

    assert train_y.index.max() < test_y.index.min()
    assert 6 not in train_y.index


def test_rejects_features_available_after_prediction_time():
    data = [{
        'prediction_at': '2025-01-01',
        'feature_at': '2025-01-02',
        'label_at': '2025-01-02',
        'feature': 1,
        'target': 1,
    }] * 5

    with pytest.raises(ValueError, match='availability'):
        DataPreprocessor.prepare_data(
            data,
            ['feature'],
            'target',
            date_column='prediction_at',
            feature_timestamp='feature_at',
            label_timestamp='label_at',
        )
