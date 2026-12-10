import numpy as np
import pandas as pd

from config import Config
from services.prediction_service import PredictionService


def sample_data(n=1000):
    rng = np.random.default_rng(42)
    df = pd.DataFrame({'purchase_frequency': rng.integers(1,50,n), 'average_order_value': rng.uniform(100,5000,n), 'days_since_last_purchase': rng.integers(1,365,n), 'customer_age_months': rng.integers(1,120,n), 'discount_percentage': rng.uniform(0,30,n)})
    df['prediction_date'] = pd.date_range('2023-01-01', periods=n, freq='D')
    df['feature_available_at'] = df['prediction_date']
    df['label_available_at'] = df['prediction_date']
    features = [
        'purchase_frequency',
        'average_order_value',
        'days_since_last_purchase',
        'customer_age_months',
        'discount_percentage',
    ]
    df['annual_revenue'] = np.maximum(0, df.purchase_frequency * df.average_order_value * (1-df.discount_percentage/100) + rng.normal(0,2000,n))
    df['churn'] = ((df.days_since_last_purchase > 180) & (df.purchase_frequency < 15)).astype(int)
    return df, features

def main():
    df, features = sample_data()
    service = PredictionService()
    for model_type in Config.SUPPORTED_MODELS:
        target = 'churn' if model_type == 'random_forest_classification' else 'annual_revenue'
        result = service.train_model(
            model_type,
            df.to_dict('records'),
            features,
            target,
            date_column='prediction_date',
            feature_timestamp='feature_available_at',
            label_timestamp='label_available_at',
        )
        print(result)
        print(service.predict(result['model_id'], df[features].head(1).to_dict('records')))

if __name__ == '__main__':
    main()
