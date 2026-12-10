import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from config import Config

class DataPreprocessor:
    @staticmethod
    def prepare_data(data, features, target, classification=False):
        df = pd.DataFrame(data)
        if not isinstance(features, list) or not features or len(set(features)) != len(features) or target in features:
            raise ValueError('Invalid feature selection')
        if not set(features + [target]).issubset(df.columns):
            raise ValueError('Missing required columns')
        df = df.dropna(subset=[target])
        X, y = df[features], df[target]
        if not classification:
            y = pd.to_numeric(y, errors='raise')
        numeric = X.select_dtypes(include=np.number).columns.tolist()
        categorical = [c for c in features if c not in numeric]
        preprocessor = ColumnTransformer([
            ('numeric', Pipeline([('imputer', SimpleImputer(strategy='median')), ('scaler', StandardScaler())]), numeric),
            ('categorical', Pipeline([('imputer', SimpleImputer(strategy='most_frequent')), ('encoder', OneHotEncoder(handle_unknown='ignore', drop='first', sparse_output=False))]), categorical)
        ])
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=Config.TEST_SIZE, random_state=Config.RANDOM_STATE, stratify=y if classification else None)
        return preprocessor.fit_transform(X_train), preprocessor.transform(X_test), y_train, y_test, preprocessor
