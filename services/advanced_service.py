"""Chronological training with durable model and prediction records."""
import datetime
import math
import uuid
from importlib.metadata import version

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, mean_absolute_error
from sklearn.model_selection import ParameterGrid, TimeSeriesSplit
from sqlalchemy import create_engine, func, insert, select, update

from config import Config
from platform_core.database import (
    advanced_models,
    advanced_training_jobs,
    metadata,
    prediction_history,
)
from platform_core.database import (
    engine as database_engine,
)
from services.advanced_model import Model
from services.model_artifacts import verified_bytes
from services.model_parameters import validate_model_parameters


def clean(x):
    if isinstance(x,dict): return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [clean(v) for v in x]
    if isinstance(x,np.generic): return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x): return None
    return x

def uid(): return str(uuid.uuid4())
def now(): return datetime.datetime.now(datetime.UTC).isoformat()

class AdvancedService:
    def __init__(self, root=None, database=None):
        self.root = root or Config.MODEL_DIR / 'advanced'
        self.root.mkdir(parents=True, exist_ok=True)
        if database is None and root is None:
            database = database_engine()
        elif database is None:
            database_path = (self.root / 'test_registry.sqlite').resolve().as_posix()
            database = create_engine(f'sqlite:///{database_path}')
            metadata.create_all(database)
        self.database = database

    def train(self,data,model_type,features,target,date_column,parameters=None,grid=None,name=None,horizon_days=30,churn_days=90,feature_timestamp=None,label_timestamp=None,cv_splits=3):
        if model_type not in Config.SUPPORTED_MODELS: raise ValueError('Unknown model')
        if not isinstance(feature_timestamp, str) or not feature_timestamp:
            raise ValueError('Feature availability timestamp is required')
        if label_timestamp is not None and (
            not isinstance(label_timestamp, str) or not label_timestamp
        ):
            raise ValueError('Label availability timestamp must be a non-empty column name')
        if name is not None and (
            not isinstance(name, str) or not name.strip() or len(name) > 255
        ):
            raise ValueError('Model name must be a non-empty string of at most 255 characters')
        if not isinstance(features, list) or not features or len(features) > 100 or any(not isinstance(f, str) or not f for f in features) or len(set(features))!=len(features) or set(features)&{target,date_column,feature_timestamp,label_timestamp}: raise ValueError('Invalid features')
        if not 1<=horizon_days<=3650 or not 1<=churn_days<=3650 or not 2<=cv_splits<=4: raise ValueError('Invalid horizon, churn or CV configuration')
        if not isinstance(data, list) or not data or len(data) > 50000: raise ValueError('Training data must contain 1-50000 rows')
        df=pd.DataFrame(data)
        if len(df.columns) > 200: raise ValueError('Training data supports at most 200 columns')
        required_columns = set(features) | {target, date_column, feature_timestamp}
        if label_timestamp is not None:
            required_columns.add(label_timestamp)
        if not required_columns.issubset(df.columns):
            raise ValueError('Training data is missing required columns')
        df[date_column]=pd.to_datetime(df[date_column],utc=True,errors='raise')
        if df[date_column].isna().any(): raise ValueError('Missing prediction date')
        feature_dates = pd.to_datetime(df[feature_timestamp], utc=True, errors='raise')
        if (
            feature_dates.isna().any()
            or (feature_dates > df[date_column]).any()
        ):
            raise ValueError('Future or missing feature timestamp')
        if target=='derived_churn':
            if 'days_until_next_purchase' not in df: raise ValueError('Churn derivation requires observed days_until_next_purchase')
            if 'days_until_next_purchase' in features or df['days_until_next_purchase'].isna().any(): raise ValueError('Invalid churn label inputs')
            if churn_days>horizon_days: raise ValueError('Churn threshold exceeds observation horizon')
            df[target]=(df['days_until_next_purchase']>churn_days).astype(int)
        df=df.dropna(subset=[target]).sort_values(date_column).reset_index(drop=True)
        dates=df[date_column]; labels=pd.to_datetime(df[label_timestamp],utc=True,errors='raise') if label_timestamp else dates+pd.to_timedelta(horizon_days,unit='D')
        if labels.isna().any() or (labels<dates).any(): raise ValueError('Invalid label availability')
        unique=dates.drop_duplicates().tolist(); n=len(unique)
        if n<15: raise ValueError('At least 15 distinct prediction dates required')
        v,t=unique[int(n*.6)],unique[int(n*.8)]
        train=df.index[(dates<v)&(labels<v)]; val=df.index[(dates>=v)&(dates<t)&(labels<t)]; test=df.index[dates>=t]
        if min(len(train),len(val),len(test))<3: raise ValueError('Insufficient rows after horizon purge')
        X=df[features]; y=pd.to_numeric(df[target],errors='raise')
        base=validate_model_parameters(
            model_type,
            {} if parameters is None else parameters,
        )
        proto=Model(model_type,base)
        if proto.classification and set(y.unique())!={0,1}: raise ValueError('Binary labels 0 and 1 required')
        if grid is not None and not isinstance(grid, dict): raise ValueError('Parameter grid must be an object')
        parameter_grid=ParameterGrid({} if grid is None else grid)
        if len(parameter_grid)>10: raise ValueError('Maximum 10 tuning candidates')
        candidates=list(parameter_grid)
        for candidate in candidates:
            validate_model_parameters(model_type, base | candidate)
        scores=[]
        train_dates=dates.loc[train].drop_duplicates().tolist()
        def score(m,idx): return f1_score(y.loc[idx],m.predict(X.loc[idx]),zero_division=0) if m.classification else -mean_absolute_error(y.loc[idx],m.predict(X.loc[idx]))
        for candidate in candidates:
            p=base|candidate; fold=[]
            for _,b in TimeSeriesSplit(n_splits=cv_splits).split(train_dates):
                cutoff=train_dates[b[0]]; end=train_dates[b[-1]]
                tr=train[(dates.loc[train]<cutoff)&(labels.loc[train]<cutoff)]; te=train[(dates.loc[train]>=cutoff)&(dates.loc[train]<=end)]
                if len(tr)<3 or len(te)<2 or (proto.classification and y.loc[tr].nunique()<2): continue
                m=Model(model_type,p).fit(X.loc[tr],y.loc[tr]); fold.append(score(m,te))
            if not fold: raise ValueError('No valid chronological CV folds; increase history or reduce horizon')
            scores.append({'parameters':p,'score':float(np.mean(fold)),'folds':len(fold)})
        best=max(scores,key=lambda x:x['score'])['parameters']; model=Model(model_type,best).fit(X.loc[train],y.loc[train]); validation=model.evaluate(X.loc[val],y.loc[val]); final=train.union(val); model.fit(X.loc[final],y.loc[final]); metrics=model.evaluate(X.loc[test],y.loc[test]); constant=int(y.loc[final].mean()>=.5) if model.classification else float(y.loc[final].median()); baseline=np.full(len(test),constant)
        meta=clean({'model_id': uid(),'name': name or model_type,'model_type': model_type,'features': features,'target': target,'parameters': best,'created_at': now(),'horizon_days': horizon_days,'churn_days': churn_days,'training_window': [str(dates.loc[final].min()),str(dates.loc[final].max())],'test_start': str(t),'split_counts': [len(train),len(val),len(test)],'cv': scores,'validation': validation,'metrics': metrics,'baseline': {'f1':f1_score(y.loc[test],baseline,zero_division=0)} if model.classification else {'mae':mean_absolute_error(y.loc[test],baseline)},'diagnostics': model.diagnostics(X.loc[test],y.loc[test]),'explanation': model.explain(),'covariance': getattr(model,'covariance',None)})
        with self.database.begin() as c:
            latest = c.execute(
                select(func.max(advanced_models.c.version)).where(
                    advanced_models.c.name == meta['name'],
                ),
            ).scalar_one()
            meta['version'] = (latest or 0) + 1
            meta['artifact'] = meta['model_id'] + '.joblib'
            meta['artifact_versions'] = {
                package: version(package)
                for package in ('joblib', 'numpy', 'pandas', 'scikit-learn', 'statsmodels')
            }
            meta['artifact_sha256'] = model.save(self.root / meta['artifact'])
            c.execute(insert(advanced_models).values(
                id=meta['model_id'],
                name=meta['name'],
                model_type=model_type,
                version=meta['version'],
                active=False,
                model_metadata=meta,
                artifact_path=meta['artifact'],
            ))
        return meta

    def list(self):
        query = select(advanced_models).order_by(
            advanced_models.c.name,
            advanced_models.c.version.desc(),
        )
        with self.database.connect() as c:
            return [
                dict(row['model_metadata']) | {'active': bool(row['active'])}
                for row in c.execute(query).mappings()
            ]

    def get(self,id):
        with self.database.connect() as c:
            row = c.execute(
                select(advanced_models.c.model_metadata, advanced_models.c.active)
                .where(advanced_models.c.id == id),
            ).mappings().first()
        if not row: raise FileNotFoundError('Model not found')
        return dict(row['model_metadata']) | {'active': bool(row['active'])}

    def activate(self,id):
        m=self.get(id)
        verified_bytes(self.root / (str(uuid.UUID(id)) + '.joblib'), m.get('artifact_sha256'))
        with self.database.begin() as c:
            c.execute(
                update(advanced_models)
                .where(advanced_models.c.name == m['name'])
                .values(active=False),
            )
            c.execute(
                update(advanced_models)
                .where(advanced_models.c.id == id)
                .values(active=True),
            )
        return self.get(id)

    def predict(self,id,data):
        m=self.get(id)
        model = Model.load(self.root / (str(uuid.UUID(id)) + '.joblib'), m.get('artifact_sha256'))
        X=pd.DataFrame(data)[m['features']]
        result=clean({
            'run_id':uid(),
            'model_id':id,
            'created_at':now(),
            'predictions':model.predict(X).tolist(),
            'probabilities':model.probabilities(X).tolist() if model.classification else None,
        })
        with self.database.begin() as c:
            c.execute(insert(prediction_history).values(
                id=result['run_id'],
                model_id=id,
                result=result,
            ))
        return result

    def history(self,id):
        with self.database.connect() as c:
            row = c.execute(
                select(prediction_history.c.result)
                .where(prediction_history.c.id == id),
            ).scalar_one_or_none()
        if row is None: raise FileNotFoundError('Prediction not found')
        return row

    def create_job(self, job_id):
        with self.database.begin() as c:
            c.execute(insert(advanced_training_jobs).values(
                id=job_id,
                status='queued',
                result=None,
            ))

    def update_job(self, job_id, status, result=None):
        with self.database.begin() as c:
            changed = c.execute(
                update(advanced_training_jobs)
                .where(advanced_training_jobs.c.id == job_id)
                .values(
                    status=status,
                    result=clean(result),
                    updated_at=func.now(),
                ),
            )
            if changed.rowcount != 1:
                raise FileNotFoundError('Training job not found')

    def job(self, job_id):
        with self.database.connect() as c:
            row = c.execute(
                select(advanced_training_jobs)
                .where(advanced_training_jobs.c.id == job_id),
            ).mappings().first()
        if row is None:
            raise FileNotFoundError('Training job not found')
        return dict(row)
