import pytest

from services.model_parameters import validate_model_parameters


@pytest.mark.parametrize(
    ('model_type', 'parameters'),
    [
        ('random_forest_regression', {'n_estimators': 200, 'max_depth': 20}),
        ('lasso', {'alpha': 1000, 'max_iter': 20000}),
        ('elastic_net', {'l1_ratio': 0, 'alpha': 0.1}),
        ('glm', {'family': 'binomial', 'maxiter': 500}),
        ('gls', {'method': 'qr', 'cov_type': 'HC3'}),
    ],
)
def test_accepts_parameters_at_documented_limits(model_type, parameters):
    assert validate_model_parameters(model_type, parameters) == parameters


@pytest.mark.parametrize(
    ('model_type', 'parameters'),
    [
        ('random_forest_regression', {'n_estimators': 201}),
        ('random_forest_regression', {'max_depth': 21}),
        ('random_forest_regression', {'max_depth': None}),
        ('random_forest_regression', {'max_leaf_nodes': None}),
        ('random_forest_regression', {'n_jobs': -1}),
        ('lasso', {'alpha': 0}),
        ('elastic_net', {'l1_ratio': 1.1}),
        ('glm', {'family': 'unknown'}),
        ('ols', {'maxiter': 100000}),
        ('ols', []),
    ],
)
def test_rejects_unsafe_or_unsupported_parameters(model_type, parameters):
    with pytest.raises((TypeError, ValueError)):
        validate_model_parameters(model_type, parameters)
