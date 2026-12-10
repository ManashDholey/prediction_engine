import numpy as np
import pandas as pd
import pytest
from services.advanced_service import AdvancedService
from config import Config
@pytest.mark.parametrize('kind',Config.SUPPORTED_MODELS)
def test_models(tmp_path,kind):
    rng=np.random.default_rng(42); n=100; x=rng.normal(size=n); classification=kind=='random_forest_classification'
    data=pd.DataFrame({'date':pd.date_range('2020-01-01',periods=n,freq='7D').astype(str),'x':x,'y':(x>0).astype(int) if classification else 3*x+rng.normal(size=n)}).to_dict('records')
    s=AdvancedService(tmp_path); m=s.train(data,kind,['x'],'y','date',horizon_days=1,parameters={'n_estimators':5} if kind.startswith('random_forest') else None); assert m['version']==1; assert s.activate(m['model_id'])['active']; r=s.predict(m['model_id'],[{'x':1}]); assert s.history(r['run_id'])==r

def test_tuning_and_leakage(tmp_path):
    n=100; dates=pd.date_range('2020-01-01',periods=n,freq='7D'); data=pd.DataFrame({'date':dates.astype(str),'available':dates.astype(str),'x':np.arange(n),'y':np.arange(n)*2}).to_dict('records'); s=AdvancedService(tmp_path)
    args=dict(data=data,model_type='lasso',features=['x'],target='y',date_column='date',horizon_days=1,feature_timestamp='available',grid={'alpha':[.01,.1]})
    m=s.train(**args); assert len(m['cv'])==2; assert s.train(**args)['version']==2
    data[0]['available']='2030-01-01'
    with pytest.raises(ValueError,match='Future'): s.train(**args)
