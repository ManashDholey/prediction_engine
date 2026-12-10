import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)


class ModelEvaluator:
    @staticmethod
    def evaluate(y_true, y_pred, classification=False):
        if classification:
            return {'accuracy': float(accuracy_score(y_true, y_pred)), 'precision': float(precision_score(y_true, y_pred, average='weighted', zero_division=0)), 'recall': float(recall_score(y_true, y_pred, average='weighted', zero_division=0)), 'f1_score': float(f1_score(y_true, y_pred, average='weighted', zero_division=0)), 'confusion_matrix': confusion_matrix(y_true, y_pred).tolist()}
        mse = mean_squared_error(y_true, y_pred)
        r2 = r2_score(y_true, y_pred)
        return {'mse': float(mse), 'rmse': float(np.sqrt(mse)), 'mae': float(mean_absolute_error(y_true, y_pred)), 'r2_score': float(r2) if np.isfinite(r2) else None}
