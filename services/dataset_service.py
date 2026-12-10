import json
import uuid
from pathlib import Path
import pandas as pd
from config import Config


class DatasetService:
    def __init__(self):
        Config.DATASET_DIR.mkdir(parents=True, exist_ok=True)

    def _path(self, dataset_id):
        return Config.DATASET_DIR / str(uuid.UUID(dataset_id))

    def upload(self, file):
        name = Path(file.filename or '').name
        suffix = Path(name).suffix.lower()
        readers = {'.csv': pd.read_csv, '.xlsx': pd.read_excel, '.json': pd.read_json}
        if suffix not in readers:
            raise ValueError('Supported formats: CSV, XLSX, JSON')
        df = readers[suffix](file.stream)
        if df.empty or len(df) > 100000 or len(df.columns) > 200:
            raise ValueError('Dataset must contain 1–100000 rows and at most 200 columns')
        df.columns = df.columns.map(str)
        if not df.columns.is_unique:
            raise ValueError('Column names must be unique')
        dataset_id = str(uuid.uuid4())
        path = self._path(dataset_id)
        path.mkdir()
        metadata = dict(dataset_id=dataset_id, filename=name, rows=len(df), columns=len(df.columns))
        df.to_json(path / 'data.json', orient='table', date_format='iso', double_precision=15)
        (path / 'metadata.json').write_text(json.dumps(metadata), encoding='utf-8')
        return metadata

    def load(self, dataset_id):
        path = self._path(dataset_id) / 'data.json'
        if not path.is_file():
            raise FileNotFoundError('Dataset not found')
        return pd.read_json(path, orient='table')

    def records(self, dataset_id):
        return json.loads(self.load(dataset_id).to_json(orient='records', date_format='iso'))

    def list(self):
        return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(Config.DATASET_DIR.glob('*/metadata.json'))]

    def preview(self, dataset_id, offset=0, limit=20):
        if offset < 0 or not 1 <= limit <= 1000:
            raise ValueError('Invalid offset or limit (1–1000)')
        df = self.load(dataset_id)
        return dict(dataset_id=dataset_id, total=len(df), offset=offset, limit=limit, records=json.loads(df.iloc[offset:offset+limit].to_json(orient='records', date_format='iso')))

    def columns(self, dataset_id):
        df = self.load(dataset_id)
        return [dict(name=c, dtype=str(df[c].dtype), missing=int(df[c].isna().sum()), unique=int(df[c].nunique())) for c in df.columns]

    def statistics(self, dataset_id):
        df = self.load(dataset_id)
        numeric = df.select_dtypes(include='number')
        return dict(rows=len(df), columns=len(df.columns), duplicate_rows=int(df.duplicated().sum()), missing_values={c:int(v) for c,v in df.isna().sum().items()}, descriptive=json.loads(df.describe(include='all').to_json()), correlation=json.loads(numeric.corr().to_json()) if len(numeric.columns) else {})

    def delete(self, dataset_id):
        import shutil
        path = self._path(dataset_id)
        if not (path / 'metadata.json').is_file():
            raise FileNotFoundError('Dataset not found')
        shutil.rmtree(path)
