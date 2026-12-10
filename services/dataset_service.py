import json
import shutil
import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, delete, insert, select

from config import Config
from platform_core.database import datasets, metadata
from platform_core.database import engine as database_engine


class DatasetService:
    def __init__(self, root=None, database=None):
        self.root = root or Config.DATASET_DIR
        self.root.mkdir(parents=True, exist_ok=True)
        if database is None and root is None:
            database = database_engine()
        elif database is None:
            database_path = (self.root / 'test_datasets.sqlite').resolve().as_posix()
            database = create_engine(f'sqlite:///{database_path}')
            metadata.create_all(database)
        self.database = database

    def _path(self, dataset_id):
        return self.root / str(uuid.UUID(dataset_id))

    def upload(self, file, owner_id):
        name = Path(file.filename or '').name
        suffix = Path(name).suffix.lower()
        readers = {'.csv': pd.read_csv, '.xlsx': pd.read_excel, '.json': pd.read_json}
        if suffix not in readers:
            raise ValueError('Supported formats: CSV, XLSX, JSON')
        if not owner_id:
            raise ValueError('Dataset owner is required')
        df = readers[suffix](file.stream)
        if df.empty or len(df) > 100000 or len(df.columns) > 200:
            raise ValueError('Dataset must contain 1-100000 rows and at most 200 columns')
        df.columns = df.columns.map(str)
        if not df.columns.is_unique:
            raise ValueError('Column names must be unique')
        dataset_id = str(uuid.uuid4())
        path = self._path(dataset_id)
        path.mkdir()
        written = False
        try:
            df.to_json(path / 'data.json', orient='table', date_format='iso', double_precision=15)
            with self.database.begin() as connection:
                connection.execute(insert(datasets).values(
                    id=dataset_id,
                    owner_id=owner_id,
                    filename=name,
                    row_count=len(df),
                    column_count=len(df.columns),
                ))
            written = True
        finally:
            if not written and path.exists():
                shutil.rmtree(path)
        return {
            'dataset_id': dataset_id,
            'filename': name,
            'rows': len(df),
            'columns': len(df.columns),
        }

    def _record(self, dataset_id, owner_id=None, admin=False):
        dataset_id = str(uuid.UUID(dataset_id))
        query = select(datasets).where(datasets.c.id == dataset_id)
        if not admin:
            if owner_id is None:
                raise ValueError('Dataset owner is required')
            query = query.where(datasets.c.owner_id == owner_id)
        with self.database.connect() as connection:
            record = connection.execute(query).mappings().first()
        if record is None:
            raise FileNotFoundError('Dataset not found')
        return record

    def load(self, dataset_id, owner_id=None, admin=False):
        record = self._record(dataset_id, owner_id, admin)
        path = self._path(record['id']) / 'data.json'
        if not path.is_file():
            raise FileNotFoundError('Dataset not found')
        return pd.read_json(path, orient='table')

    def records(self, dataset_id, owner_id=None, admin=False):
        return json.loads(
            self.load(dataset_id, owner_id, admin)
            .to_json(orient='records', date_format='iso'),
        )

    def list(self, owner_id=None, admin=False):
        query = select(datasets).order_by(datasets.c.created_at.desc())
        if not admin:
            if owner_id is None:
                raise ValueError('Dataset owner is required')
            query = query.where(datasets.c.owner_id == owner_id)
        with self.database.connect() as connection:
            return [
                {
                    'dataset_id': row['id'],
                    'filename': row['filename'],
                    'rows': row['row_count'],
                    'columns': row['column_count'],
                    'created_at': row['created_at'].isoformat() if row['created_at'] else None,
                }
                for row in connection.execute(query).mappings()
            ]

    def preview(self, dataset_id, offset=0, limit=20, owner_id=None, admin=False):
        if offset < 0 or not 1 <= limit <= 1000:
            raise ValueError('Invalid offset or limit (1–1000)')
        df = self.load(dataset_id, owner_id, admin)
        return {'dataset_id': dataset_id, 'total': len(df), 'offset': offset, 'limit': limit, 'records': json.loads(df.iloc[offset:offset+limit].to_json(orient='records', date_format='iso'))}

    def columns(self, dataset_id, owner_id=None, admin=False):
        df = self.load(dataset_id, owner_id, admin)
        return [{'name': c, 'dtype': str(df[c].dtype), 'missing': int(df[c].isna().sum()), 'unique': int(df[c].nunique())} for c in df.columns]

    def statistics(self, dataset_id, owner_id=None, admin=False):
        df = self.load(dataset_id, owner_id, admin)
        numeric = df.select_dtypes(include='number')
        return {'rows': len(df), 'columns': len(df.columns), 'duplicate_rows': int(df.duplicated().sum()), 'missing_values': {c:int(v) for c,v in df.isna().sum().items()}, 'descriptive': json.loads(df.describe(include='all').to_json()), 'correlation': json.loads(numeric.corr().to_json()) if len(numeric.columns) else {}}

    def delete(self, dataset_id, owner_id=None, admin=False):
        record = self._record(dataset_id, owner_id, admin)
        with self.database.begin() as connection:
            connection.execute(delete(datasets).where(datasets.c.id == record['id']))
        path = self._path(record['id'])
        if path.exists():
            shutil.rmtree(path)
