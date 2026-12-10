from services.sales_features import basket_affinity, compare_samples, features


def test_future_excluded():
    rows=[{'customer_id': 1,'ordered_at': '2024-01-01','revenue': 10},{'customer_id': 1,'ordered_at': '2025-01-01','revenue': 100}]
    assert features(rows,'2024-06-01').iloc[0].monetary==10

def test_empty_features_have_a_stable_schema():
    result = features([], '2024-06-01')
    assert result.empty
    assert result.columns.tolist() == [
        'customer_id',
        'frequency',
        'monetary',
        'recency',
        'frequency_score',
        'monetary_score',
        'recency_score',
        'segment',
    ]

def test_missing_feature_values_do_not_create_empty_customer_rows():
    result = features(
        [{'customer_id': None, 'ordered_at': '2024-01-01', 'revenue': None}],
        '2024-06-01',
    )
    assert result.empty

def test_basket(): assert basket_affinity([[1,2],[1]])[0]['support']==.5

def test_stats(): assert 0<=compare_samples([1,2],[3,4])['p_value']<=1
