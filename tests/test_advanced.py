import numpy as np
import pandas as pd
import pytest

from config import Config
from services.advanced_service import AdvancedService


@pytest.mark.parametrize('kind',Config.SUPPORTED_MODELS)
def test_models(tmp_path,kind):
    rng=np.random.default_rng(42); n=100; x=rng.normal(size=n); classification=kind=='random_forest_classification'
    dates=pd.date_range('2020-01-01',periods=n,freq='7D')
    data=pd.DataFrame({'date':dates.astype(str),'feature_available_at':dates.astype(str),'x':x,'y':(x>0).astype(int) if classification else 3*x+rng.normal(size=n)}).to_dict('records')
    s=AdvancedService(tmp_path); m=s.train(data,kind,['x'],'y','date',horizon_days=1,feature_timestamp='feature_available_at',parameters={'n_estimators':10} if kind.startswith('random_forest') else None); assert m['version']==1; assert s.activate(m['model_id'])['active']; r=s.predict(m['model_id'],[{'x':1}]); assert s.history(r['run_id'])==r

def test_tuning_and_leakage(tmp_path):
    n=100; dates=pd.date_range('2020-01-01',periods=n,freq='7D'); data=pd.DataFrame({'date':dates.astype(str),'available':dates.astype(str),'x':np.arange(n),'y':np.arange(n)*2}).to_dict('records'); s=AdvancedService(tmp_path)
    args={'data': data,'model_type': 'lasso','features': ['x'],'target': 'y','date_column': 'date','horizon_days': 1,'feature_timestamp': 'available','grid': {'alpha':[.01,.1]}}
    m=s.train(**args); assert len(m['cv'])==2; assert s.train(**args)['version']==2
    data[0]['available']='2030-01-01'
    with pytest.raises(ValueError,match='Future'): s.train(**args)

def test_training_requires_feature_availability_timestamp(tmp_path):
    service = AdvancedService(tmp_path)
    with pytest.raises(ValueError, match='Feature availability timestamp is required'):
        service.train(
            [],
            'lasso',
            ['x'],
            'y',
            'date',
        )


def test_artifact_tampering_rejected_before_load(tmp_path, monkeypatch):
    import joblib

    from services.model_artifacts import load_standalone, save_standalone

    dates = pd.date_range("2024-01-01", periods=100, freq="7D").astype(str)
    data = pd.DataFrame(
        {"date": dates, "available": dates, "x": range(100), "y": range(100)}
    ).to_dict("records")
    service = AdvancedService(tmp_path)
    item = service.train(
        data, "lasso", ["x"], "y", "date", horizon_days=1, feature_timestamp="available"
    )
    model_id = item["model_id"]
    restored = AdvancedService(tmp_path)
    assert restored.predict(model_id, [{"x": 1}])["predictions"]
    path = tmp_path / item["artifact"]
    standalone = tmp_path / "independent.joblib"
    save_standalone(standalone, {"a": 1})
    path.write_bytes(b"corrupt")
    standalone.write_bytes(b"corrupt")
    monkeypatch.setattr(
        joblib, "load", lambda *_: pytest.fail("unverified bytes reached deserializer")
    )
    with pytest.raises(ValueError, match="integrity"):
        restored.predict(model_id, [{"x": 1}])
    with pytest.raises(ValueError, match="integrity"):
        restored.activate(model_id)
    with pytest.raises(ValueError, match="integrity"):
        load_standalone(standalone)


@pytest.mark.parametrize("kind", Config.SUPPORTED_MODELS)
def test_metric_reproduction_and_restored_model(tmp_path, kind):
    import shutil

    rng = np.random.default_rng(24)
    x = rng.normal(size=150)
    classification = kind == "random_forest_classification"
    y = (
        (x > 0).astype(int)
        if classification
        else 4 * x + rng.normal(scale=0.1, size=len(x))
    )
    dates = pd.date_range("2023-01-01", periods=len(x), freq="7D").astype(str)
    frame = pd.DataFrame({"date": dates, "available": dates, "x": x, "y": y})
    arguments = {
        "model_type": kind,
        "features": ["x"],
        "target": "y",
        "date_column": "date",
        "feature_timestamp": "available",
        "horizon_days": 1,
        "parameters": {"n_estimators": 10}
        if kind.startswith("random_forest")
        else None,
    }
    service = AdvancedService(tmp_path / "original")
    trained = service.train(frame.to_dict("records"), **arguments)
    service.activate(trained["model_id"])
    rows = frame.iloc[120:][["x"]].to_dict("records")
    actual = service.predict(trained["model_id"], rows)
    preds = np.array(actual["predictions"])
    truth = y[120:]
    if classification:
        metric = "f1"

        def score(values):
            return 2 * (truth * values).sum() / (truth.sum() + values.sum())

        baseline = np.full(len(truth), int(y[:120].mean() >= 0.5))
        assert np.mean((np.array(actual["probabilities"]) - truth) ** 2) < 0.25
    else:
        metric = "mae"

        def score(values):
            return np.abs(truth - values).mean()

        baseline = np.full(len(truth), np.median(y[:120]))
    assert trained["metrics"][metric] == pytest.approx(score(preds))
    assert trained["baseline"][metric] == pytest.approx(score(baseline))
    assert (
        score(preds) > score(baseline)
        if classification
        else score(preds) < score(baseline)
    )
    service.database.dispose()
    shutil.copytree(tmp_path / "original", tmp_path / "restored")
    restored = AdvancedService(tmp_path / "restored")
    assert (
        restored.predict(trained["model_id"], rows)["predictions"]
        == actual["predictions"]
    )
    frame["y"] = rng.permutation(y)
    shuffled = restored.train(frame.to_dict("records"), **arguments)
    shuffled_score = shuffled["metrics"][metric]
    assert (
        shuffled_score < score(preds)
        if classification
        else shuffled_score > score(preds)
    )
