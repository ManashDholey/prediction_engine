import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from config import Config


class DataPreprocessor:
    @staticmethod
    def prepare_data(
        data,
        features,
        target,
        classification=False,
        date_column=None,
        feature_timestamp=None,
        label_timestamp=None,
    ):
        df = pd.DataFrame(data)
        if (
            not isinstance(features, list)
            or not features
            or len(set(features)) != len(features)
            or target in features
            or date_column in features
            or feature_timestamp in features
            or label_timestamp in features
        ):
            raise ValueError('Invalid feature selection')
        required = set(features + [target, date_column, feature_timestamp, label_timestamp])
        required.discard(None)
        if not required.issubset(df.columns):
            raise ValueError('Missing required columns')
        if date_column is None or feature_timestamp is None or label_timestamp is None:
            raise ValueError('Prediction, feature and label timestamps are required')
        df[date_column] = pd.to_datetime(df[date_column], utc=True, errors='raise')
        feature_dates = pd.to_datetime(df[feature_timestamp], utc=True, errors='raise')
        label_dates = pd.to_datetime(df[label_timestamp], utc=True, errors='raise')
        if (
            df[date_column].isna().any()
            or feature_dates.isna().any()
            or label_dates.isna().any()
            or (feature_dates > df[date_column]).any()
            or (label_dates < df[date_column]).any()
        ):
            raise ValueError('Invalid feature or label availability timestamp')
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
        ordered = df.sort_values(date_column, kind='stable')
        unique_dates = ordered[date_column].drop_duplicates().tolist()
        split_index = int(len(unique_dates) * (1 - Config.TEST_SIZE))
        if split_index < 1 or split_index >= len(unique_dates):
            raise ValueError('Insufficient rows for chronological train/test split')
        test_start = unique_dates[split_index]
        train_mask = (df[date_column] < test_start) & (label_dates.loc[df.index] < test_start)
        test_mask = df[date_column] >= test_start
        train_index = df.index[train_mask]
        test_index = df.index[test_mask]
        if train_index.empty or test_index.empty:
            raise ValueError('Insufficient rows after chronological label-availability split')
        X_train, X_test = X.loc[train_index], X.loc[test_index]
        y_train, y_test = y.loc[train_index], y.loc[test_index]
        return preprocessor.fit_transform(X_train), preprocessor.transform(X_test), y_train, y_test, preprocessor
