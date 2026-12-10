from io import BytesIO

import pytest
from werkzeug.datastructures import FileStorage

from services.dataset_service import DatasetService


def csv_upload(filename='sales.csv'):
    return FileStorage(
        stream=BytesIO(b'customer_id,revenue\n1,12.50\n2,20.00\n'),
        filename=filename,
        content_type='text/csv',
    )


def test_dataset_metadata_persists_and_is_owner_scoped(tmp_path):
    service = DatasetService(root=tmp_path)
    uploaded = service.upload(csv_upload(), owner_id=10)

    assert service.list(owner_id=10)[0]['dataset_id'] == uploaded['dataset_id']
    assert service.records(uploaded['dataset_id'], owner_id=10) == [
        {'customer_id': 1, 'revenue': 12.5},
        {'customer_id': 2, 'revenue': 20.0},
    ]
    assert service.list(owner_id=11) == []
    with pytest.raises(FileNotFoundError):
        service.records(uploaded['dataset_id'], owner_id=11)


def test_dataset_upload_rejects_unsupported_extensions(tmp_path):
    service = DatasetService(root=tmp_path)

    with pytest.raises(ValueError, match='Supported formats'):
        service.upload(csv_upload('sales.txt'), owner_id=10)


def test_dataset_ids_cannot_be_used_as_paths(tmp_path):
    service = DatasetService(root=tmp_path)

    with pytest.raises(ValueError):
        service.load('..\\outside', owner_id=10)
