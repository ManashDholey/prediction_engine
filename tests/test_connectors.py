from io import BytesIO, StringIO

import pytest

from services.connectors import FileConnector


def test_csv_connector_yields_bounded_chunks(monkeypatch):
    rows = 'external_id\n' + ''.join(f'order-{index}\n' for index in range(501))
    connector = FileConnector(StringIO(rows), 'csv')

    batches = list(connector.batches())

    assert [len(batch) for batch in batches] == [500, 1]

    monkeypatch.setattr(FileConnector, 'MAX_ROWS', 500)
    with pytest.raises(ValueError, match='500-row limit'):
        list(FileConnector(StringIO(rows), 'csv').batches())


def test_excel_connector_enforces_column_limit():
    openpyxl = pytest.importorskip('openpyxl')
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.append([f'column-{index}' for index in range(201)])
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)

    with pytest.raises(ValueError, match='200-column limit'):
        list(FileConnector(stream, 'xlsx').batches())


def test_csv_connector_rejects_empty_data():
    with pytest.raises(ValueError, match='no data rows'):
        list(FileConnector(StringIO('external_id\n'), 'csv').batches())


def test_rest_redirects_require_https():
    from urllib.request import Request

    from services.connectors import HTTPSRedirectHandler

    handler = HTTPSRedirectHandler()
    args = (Request("https://example.invalid/"), None, 302, "Found", {})
    with pytest.raises(ValueError, match="HTTPS required"):
        handler.redirect_request(*args, "http://example.invalid/export")
    target = "https://example.invalid/export"
    assert handler.redirect_request(*args, target).full_url == target


def test_rest_connector_uses_https_redirect_handler(monkeypatch):
    from services import connectors

    class Opener:
        def open(self, url, timeout):
            assert url == "https://example.invalid/export"
            return BytesIO(b'[{"quantity": 1}]')

    def build(handler):
        assert isinstance(handler, connectors.HTTPSRedirectHandler)
        return Opener()

    monkeypatch.setattr(connectors, "build_opener", build)
    monkeypatch.setenv("SOURCE_REST_URL", "https://example.invalid/export")
    assert list(connectors.RESTConnector().batches()) == [[{"quantity": 1}]]
