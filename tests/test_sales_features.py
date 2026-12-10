from services.sales_features import features,basket_affinity,compare_samples

def test_future_excluded():
    rows=[dict(customer_id=1,ordered_at='2024-01-01',revenue=10),dict(customer_id=1,ordered_at='2025-01-01',revenue=100)]
    assert features(rows,'2024-06-01').iloc[0].monetary==10

def test_basket(): assert basket_affinity([[1,2],[1]])[0]['support']==.5

def test_stats(): assert 0<=compare_samples([1,2],[3,4])['p_value']<=1
