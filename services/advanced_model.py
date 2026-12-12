"""Fold-local preprocessing and common estimator interface."""
import joblib
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.base import BaseEstimator
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import ElasticNet, Lasso
from sklearn.metrics import (
    auc,
    average_precision_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson, jarque_bera

from services.model_artifacts import save_artifact, verified_bytes


class Model(BaseEstimator):
    def __init__(self, kind, parameters=None):
        self.kind = kind
        self.parameters = parameters

    @property
    def classification(self):
        return self.kind == 'random_forest_classification' or (self.kind == 'glm' and (self.parameters or {}).get('family') == 'binomial')

    def fit(self, X, y):
        p = dict(self.parameters or {})
        numeric = X.select_dtypes(include=np.number).columns.tolist()
        categorical = [c for c in X if c not in numeric]
        self.preprocessing = ColumnTransformer([
            ('num', Pipeline([('impute', SimpleImputer(strategy='median')), ('scale', StandardScaler())]), numeric),
            ('cat', Pipeline([('impute', SimpleImputer(strategy='most_frequent')), ('encode', OneHotEncoder(handle_unknown='ignore', drop='first', sparse_output=False))]), categorical)])
        z = self.preprocessing.fit_transform(X)
        self.names = self.preprocessing.get_feature_names_out().tolist()
        self.statistical = self.kind in ('ols','gls','glm')
        if self.statistical:
            z = sm.add_constant(z, has_constant='add')
            if self.kind == 'ols': self.estimator = sm.OLS(y,z).fit(**p)
            elif self.kind == 'gls':
                # Feasible GLS: estimate AR(1) covariance from training residuals.
                from scipy.linalg import toeplitz
                if len(y)>3000: raise ValueError('GLS limited to 3000 training rows')
                r = np.asarray(sm.OLS(y,z).fit().resid)
                rho = float(np.clip(np.dot(r[1:],r[:-1])/max(np.dot(r[:-1],r[:-1]),1e-12),-.95,.95))
                self.covariance = {'method':'training residual AR(1), equally spaced observations assumed','rho':rho}
                self.estimator = sm.GLS(y,z,sigma=toeplitz(rho**np.arange(len(y)))).fit(**p)
            else:
                family = p.pop('family','gaussian')
                families = {'gaussian':sm.families.Gaussian(), 'binomial':sm.families.Binomial(), 'poisson':sm.families.Poisson(), 'gamma':sm.families.Gamma(link=sm.families.links.Log())}
                self.estimator = sm.GLM(y,z,family=families[family]).fit(**p)
        else:
            cls = {'random_forest_regression':RandomForestRegressor,'random_forest_classification':RandomForestClassifier,'lasso':Lasso,'elastic_net':ElasticNet}[self.kind]
            defaults = {'random_state':42}
            if self.kind.startswith('random_forest'): defaults.update(n_estimators=100,n_jobs=1,max_depth=15)
            else: defaults.update(max_iter=10000,alpha=.1)
            self.estimator = cls(**(defaults|p)).fit(z,y)
        return self

    def transform(self,X):
        z=self.preprocessing.transform(X)
        return sm.add_constant(z,has_constant='add') if self.statistical else z

    def probabilities(self,X):
        z=self.transform(X)
        return np.asarray(self.estimator.predict(z)) if self.statistical else self.estimator.predict_proba(z)[:,list(self.estimator.classes_).index(1)]

    def predict(self,X):
        if self.classification: return (self.probabilities(X)>=.5).astype(int)
        return np.asarray(self.estimator.predict(self.transform(X)))

    def evaluate(self,X,y):
        pred=self.predict(X)
        if self.classification:
            prob=self.probabilities(X); both=len(np.unique(y))==2
            precision,recall,_=precision_recall_curve(y,prob) if both else ([],[],[])
            return {'precision': precision_score(y,pred,zero_division=0),'recall': recall_score(y,pred,zero_division=0),'f1': f1_score(y,pred,zero_division=0),'roc_auc': roc_auc_score(y,prob) if both else None,'pr_auc': auc(recall,precision) if both else None,'average_precision': average_precision_score(y,prob) if both else None,'confusion_matrix': confusion_matrix(y,pred,labels=[0,1]).tolist()}
        return {'mae': mean_absolute_error(y,pred),'rmse': float(np.sqrt(mean_squared_error(y,pred))),'r2': r2_score(y,pred)}

    def explain(self):
        e=self.estimator
        names=['intercept']+self.names if self.statistical else self.names
        values=getattr(e,'params',getattr(e,'coef_',getattr(e,'feature_importances_',[])))
        result={'kind':'importance' if hasattr(e,'feature_importances_') else 'coefficient','features':dict(zip(names,np.asarray(values).tolist()))}
        if self.statistical:
            result.update(p_values=dict(zip(names,np.asarray(e.pvalues).tolist())),confidence_intervals=dict(zip(names,np.asarray(e.conf_int()).tolist())))
        return result

    def diagnostics(self,X,y):
        z=self.preprocessing.transform(X); r=np.asarray(y)-self.predict(X)
        design=sm.add_constant(z,has_constant='add')
        vif={name:float(variance_inflation_factor(design,i+1)) for i,name in enumerate(self.names)} if z.shape[1]<=50 else None
        return {'vif':vif,'condition_number':float(np.linalg.cond(design)), 'residual_mean':float(r.mean()),'durbin_watson':float(durbin_watson(r)), 'jarque_bera_p':float(jarque_bera(r)[1]) if not self.classification else None,'class_counts':pd.Series(y).value_counts().to_dict() if self.classification else None}

    def save(self, path):
        return save_artifact(path, self)
    @staticmethod
    def load(path, digest):
        return joblib.load(verified_bytes(path, digest))
