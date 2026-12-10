from pathlib import Path


class Config:
    DATASET_DIR = Path(__file__).resolve().parent / 'datasets'
    MODEL_DIR = Path(__file__).resolve().parent / 'trained_models'
    TEST_SIZE = 0.2
    RANDOM_STATE = 42
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    SUPPORTED_MODELS = (
        'ols', 'gls', 'glm', 'random_forest_regression',
        'random_forest_classification', 'lasso', 'elastic_net',
    )
