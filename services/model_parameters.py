"""Limits for caller-controlled model training options."""

from numbers import Integral, Real

from config import Config

_COMMON_REGRESSION = {
    'alpha', 'max_iter', 'tol', 'fit_intercept', 'positive',
}
_PARAMETERS = {
    'ols': {'method', 'cov_type', 'use_t'},
    'gls': {'method', 'cov_type', 'use_t'},
    'glm': {'family', 'maxiter', 'tol', 'method', 'wls_method'},
    'random_forest_regression': {
        'n_estimators', 'max_depth', 'min_samples_split', 'min_samples_leaf',
        'max_features', 'max_leaf_nodes', 'bootstrap', 'ccp_alpha',
    },
    'random_forest_classification': {
        'n_estimators', 'max_depth', 'min_samples_split', 'min_samples_leaf',
        'max_features', 'max_leaf_nodes', 'bootstrap', 'class_weight',
        'ccp_alpha',
    },
    'lasso': _COMMON_REGRESSION | {'selection'},
    'elastic_net': _COMMON_REGRESSION | {'l1_ratio', 'selection'},
}


def _bounded_number(name, value, minimum, maximum, *, integral=False):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f'{name} must be a number between {minimum} and {maximum}')
    if integral and not isinstance(value, Integral):
        raise TypeError(f'{name} must be an integer between {minimum} and {maximum}')
    if not minimum <= value <= maximum:
        raise ValueError(f'{name} must be between {minimum} and {maximum}')


def validate_model_parameters(model_type, parameters):
    if model_type not in Config.SUPPORTED_MODELS:
        raise ValueError('Unknown model')
    if not isinstance(parameters, dict):
        raise TypeError('Model parameters must be an object')

    unknown = set(parameters) - _PARAMETERS[model_type]
    if unknown:
        raise ValueError(f'Unsupported {model_type} parameters: {", ".join(sorted(unknown))}')

    if model_type == 'glm':
        if parameters.get('family', 'gaussian') not in {
            'gaussian', 'binomial', 'poisson', 'gamma',
        }:
            raise ValueError('Unsupported GLM family')
        _bounded_number('maxiter', parameters.get('maxiter', 100), 1, 500, integral=True)
        _bounded_number('tol', parameters.get('tol', 1e-8), 1e-10, 0.1)
        if parameters.get('method', 'IRLS') not in {'IRLS', 'newton', 'bfgs', 'lbfgs'}:
            raise ValueError('Unsupported GLM fitting method')
        if parameters.get('wls_method', 'lstsq') not in {'lstsq', 'pinv', 'qr'}:
            raise ValueError('Unsupported GLM WLS method')
        return dict(parameters)

    if model_type in {'ols', 'gls'}:
        if parameters.get('method', 'pinv') not in {'pinv', 'qr'}:
            raise ValueError('Unsupported linear model fitting method')
        if parameters.get('cov_type', 'nonrobust') not in {
            'nonrobust', 'HC0', 'HC1', 'HC2', 'HC3',
        }:
            raise ValueError('Unsupported covariance type')
        if 'use_t' in parameters and not isinstance(parameters['use_t'], bool):
            raise ValueError('use_t must be a boolean')
        return dict(parameters)

    if 'n_estimators' in parameters:
        _bounded_number('n_estimators', parameters['n_estimators'], 10, 200, integral=True)
    if 'max_depth' in parameters:
        _bounded_number('max_depth', parameters['max_depth'], 1, 20, integral=True)
    if 'min_samples_split' in parameters:
        _bounded_number('min_samples_split', parameters['min_samples_split'], 2, 50, integral=True)
    if 'min_samples_leaf' in parameters:
        _bounded_number('min_samples_leaf', parameters['min_samples_leaf'], 1, 20, integral=True)
    if 'max_leaf_nodes' in parameters:
        _bounded_number('max_leaf_nodes', parameters['max_leaf_nodes'], 2, 500, integral=True)
    if 'max_features' in parameters:
        value = parameters['max_features']
        if isinstance(value, bool) or (
            not isinstance(value, (str, Real, type(None)))
            or isinstance(value, Real) and not 0 < value <= 1
            or isinstance(value, str) and value not in {'sqrt', 'log2'}
        ):
            raise ValueError('Invalid max_features')
    if 'bootstrap' in parameters and not isinstance(parameters['bootstrap'], bool):
        raise ValueError('bootstrap must be a boolean')
    if 'class_weight' in parameters and parameters['class_weight'] not in {
        None, 'balanced', 'balanced_subsample',
    }:
        raise ValueError('Unsupported class_weight')
    if 'ccp_alpha' in parameters:
        _bounded_number('ccp_alpha', parameters['ccp_alpha'], 0, 1)

    if 'alpha' in parameters:
        _bounded_number('alpha', parameters['alpha'], 1e-8, 1000)
    if 'max_iter' in parameters:
        _bounded_number('max_iter', parameters['max_iter'], 100, 20000, integral=True)
    if 'tol' in parameters:
        _bounded_number('tol', parameters['tol'], 1e-8, 0.1)
    if 'l1_ratio' in parameters:
        _bounded_number('l1_ratio', parameters['l1_ratio'], 0, 1)
    for name in ('fit_intercept', 'positive'):
        if name in parameters and not isinstance(parameters[name], bool):
            raise ValueError(f'{name} must be a boolean')
    if parameters.get('selection', 'cyclic') not in {'cyclic', 'random'}:
        raise ValueError('Unsupported feature selection method')
    return dict(parameters)
