"""Chronological training, persistent registry and local asynchronous jobs."""
import json, uuid, sqlite3, datetime, math
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit, ParameterGrid
from sklearn.metrics import mean_absolute_error, f1_score
from config import Config
from services.advanced_model import Model

POOL=ThreadPoolExecutor(max_workers=1)
def clean(x):
    if isinstance(x,dict): return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [clean(v) for v in x]
    if isinstance(x,np.generic): return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x): return None
    return x

def uid(): return str(uuid.uuid4())
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

class AdvancedService:
    def __init__(self,root=None):
        self.root=root or Config.MODEL_DIR/'advanced'; self.root.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript('CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, name TEXT, version INTEGER, active INTEGER, metadata TEXT, UNIQUE(name,version)); CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,status TEXT,result TEXT); CREATE TABLE IF NOT EXISTS history(id TEXT PRIMARY KEY,model_id TEXT,result TEXT);')
    def db(self): return sqlite3.connect(self.root/'registry.sqlite',timeout=30)
    def train(self,data,model_type,features,target,date_column,parameters=None,grid=None,name=None,horizon_days=30,churn_days=90,feature_timestamp=None,label_timestamp=None,cv_splits=3):
        if model_type not in Config.SUPPORTED_MODELS: raise ValueError('Unknown model')
        if not features or len(set(features))!=len(features) or set(features)&{target,date_column,feature_timestamp,label_timestamp}: raise ValueError('Invalid features')
        if not 1<=horizon_days<=3650 or not 1<=churn_days<=3650 or not 2<=cv_splits<=5: raise ValueError('Invalid horizon, churn or CV configuration')
        df=pd.DataFrame(data); df[date_column]=pd.to_datetime(df[date_column],utc=True,errors='raise')
        if df[date_column].isna().any(): raise ValueError('Missing prediction date')
        if feature_timestamp and (pd.to_datetime(df[feature_timestamp],utc=True,errors='raise').isna() | (pd.to_datetime(df[feature_timestamp],utc=True)>df[date_column])).any(): raise ValueError('Future or missing feature timestamp')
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
        X=df[features]; y=pd.to_numeric(df[target],errors='raise'); base=parameters or {}; proto=Model(model_type,base)
        if proto.classification and set(y.unique())!={0,1}: raise ValueError('Binary labels 0 and 1 required')
        if grid and len(ParameterGrid(grid))>20: raise ValueError('Maximum 20 tuning candidates')
        candidates=list(ParameterGrid(grid or {})); scores=[]
        train_dates=dates.loc[train].drop_duplicates().tolist()
        def score(m,idx): return f1_score(y.loc[idx],m.predict(X.loc[idx]),zero_division=0) if m.classification else -mean_absolute_error(y.loc[idx],m.predict(X.loc[idx]))
        for candidate in candidates:
            p=base|candidate; fold=[]
            for a,b in TimeSeriesSplit(n_splits=cv_splits).split(train_dates):
                cutoff=train_dates[b[0]]; end=train_dates[b[-1]]
                tr=train[(dates.loc[train]<cutoff)&(labels.loc[train]<cutoff)]; te=train[(dates.loc[train]>=cutoff)&(dates.loc[train]<=end)]
                if len(tr)<3 or len(te)<2 or (proto.classification and y.loc[tr].nunique()<2): continue
                m=Model(model_type,p).fit(X.loc[tr],y.loc[tr]); fold.append(score(m,te))
            if not fold: raise ValueError('No valid chronological CV folds; increase history or reduce horizon')
            scores.append({'parameters':p,'score':float(np.mean(fold)),'folds':len(fold)})
        best=max(scores,key=lambda x:x['score'])['parameters']; model=Model(model_type,best).fit(X.loc[train],y.loc[train]); validation=model.evaluate(X.loc[val],y.loc[val]); final=train.union(val); model.fit(X.loc[final],y.loc[final]); metrics=model.evaluate(X.loc[test],y.loc[test]); constant=int(y.loc[final].mean()>=.5) if model.classification else float(y.loc[final].median()); baseline=np.full(len(test),constant)
        meta=clean(dict(model_id=uid(),name=name or model_type,model_type=model_type,features=features,target=target,parameters=best,created_at=now(),horizon_days=horizon_days,churn_days=churn_days,training_window=[str(dates.loc[final].min()),str(dates.loc[final].max())],test_start=str(t),split_counts=[len(train),len(val),len(test)],cv=scores,validation=validation,metrics=metrics,baseline={'f1':f1_score(y.loc[test],baseline,zero_division=0)} if model.classification else {'mae':mean_absolute_error(y.loc[test],baseline)},diagnostics=model.diagnostics(X.loc[test],y.loc[test]),explanation=model.explain(),covariance=getattr(model,'covariance',None)))
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE'); meta['version']=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM models WHERE name=?',(meta['name'],)).fetchone()[0]; meta['artifact']=meta['model_id']+'.joblib'; model.save(self.root/meta['artifact']); c.execute('INSERT INTO models VALUES(?,?,?,?,?)',(meta['model_id'],meta['name'],meta['version'],0,json.dumps(meta,allow_nan=False)))
        return meta
    def list(self):
        with self.db() as c: return [json.loads(m)|{'active':bool(a)} for m,a in c.execute('SELECT metadata,active FROM models ORDER BY name,version DESC')]
    def get(self,id):
        with self.db() as c: row=c.execute('SELECT metadata,active FROM models WHERE id=?',(id,)).fetchone()
        if not row: raise FileNotFoundError('Model not found')
        return json.loads(row[0])|{'active':bool(row[1])}
    def activate(self,id):
        m=self.get(id)
        with self.db() as c:
            c.execute('UPDATE models SET active=0 WHERE name=?',(m['name'],)); c.execute('UPDATE models SET active=1 WHERE id=?',(id,))
        return self.get(id)
    def predict(self,id,data):
        m=self.get(id); model=Model.load(self.root/(str(uuid.UUID(id))+'.joblib')); X=pd.DataFrame(data)[m['features']]; result=clean({'run_id':uid(),'model_id':id,'created_at':now(),'predictions':model.predict(X).tolist(),'probabilities':model.probabilities(X).tolist() if model.classification else None})
        with self.db() as c: c.execute('INSERT INTO history VALUES(?,?,?)',(result['run_id'],id,json.dumps(result,allow_nan=False)))
        return result
    def history(self,id):
        with self.db() as c: row=c.execute('SELECT result FROM history WHERE id=?',(id,)).fetchone()
        if not row: raise FileNotFoundError('Prediction not found')
        return json.loads(row[0])
    def submit(self,**kwargs):
        id=uid()
        with self.db() as c: c.execute('INSERT INTO jobs VALUES(?,?,?)',(id,'queued','null'))
        def run():
            with self.db() as c: c.execute('UPDATE jobs SET status=? WHERE id=?',('running',id))
            try: result=self.train(**kwargs); status='completed'
            except Exception as e: result={'error':str(e)}; status='failed'
            with self.db() as c: c.execute('UPDATE jobs SET status=?,result=? WHERE id=?',(status,json.dumps(result),id))
        POOL.submit(run); return {'job_id':id,'status':'queued'}
    def job(self,id):
        with self.db() as c: row=c.execute('SELECT status,result FROM jobs WHERE id=?',(id,)).fetchone()
        if not row: raise FileNotFoundError('Job not found')
        return {'job_id':id,'status':row[0],'result':json.loads(row[1])}
