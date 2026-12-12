"""Allowlisted data adapters; remote connection secrets are deployment configuration."""
import json
import os
import time
from abc import ABC, abstractmethod
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import openpyxl
from sqlalchemy import create_engine, text


class Connector(ABC):
    @abstractmethod
    def batches(self): ...
class FileConnector(Connector):
    MAX_ROWS = 100000
    MAX_COLUMNS = 200

    def __init__(self,file,kind): self.file=file; self.kind=kind
    def batches(self):
        if self.kind=='csv':
            import pandas as pd

            row_count = 0
            for frame in pd.read_csv(self.file,chunksize=500):
                if len(frame.columns) > self.MAX_COLUMNS:
                    raise ValueError(
                        f'File exceeds the {self.MAX_COLUMNS}-column limit',
                    )
                row_count += len(frame)
                if row_count > self.MAX_ROWS:
                    raise ValueError(f'File exceeds the {self.MAX_ROWS}-row limit')
                yield frame.to_dict('records')
            if not row_count:
                raise ValueError('File contains no data rows')
        else:
            workbook = openpyxl.load_workbook(self.file, read_only=True, data_only=True)
            try:
                worksheet = workbook.active
                rows = worksheet.iter_rows(values_only=True)
                headers = next(rows, None)
                if not headers:
                    raise ValueError('File is missing a header row')
                if len(headers) > self.MAX_COLUMNS:
                    raise ValueError(
                        f'File exceeds the {self.MAX_COLUMNS}-column limit',
                    )
                if len(set(headers)) != len(headers):
                    raise ValueError('File contains duplicate column names')
                row_count = 0
                batch = []
                for values in rows:
                    if not any(value is not None for value in values):
                        continue
                    row_count += 1
                    if row_count > self.MAX_ROWS:
                        raise ValueError(
                            f'File exceeds the {self.MAX_ROWS}-row limit',
                        )
                    batch.append(dict(zip(headers, values)))
                    if len(batch) == 500:
                        yield batch
                        batch = []
                if batch:
                    yield batch
                if not row_count:
                    raise ValueError('File contains no data rows')
            finally:
                workbook.close()
class MySQLConnector(Connector):
    def batches(self):
        import pandas as pd

        engine=create_engine(os.environ['SOURCE_MYSQL_URL'])
        try:
            with engine.connect() as c:
                for frame in pd.read_sql(text('SELECT external_id, customer_id, ordered_at, product_id, quantity, unit_price FROM sales_export'),c,chunksize=500): yield frame.to_dict('records')
        finally: engine.dispose()


class HTTPSRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("HTTPS required for REST redirects")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class RESTConnector(Connector):
    MAX_RESPONSE_BYTES = 8 * 1024 * 1024

    def batches(self):
        url=os.environ['SOURCE_REST_URL']
        if not url.startswith('https://'): raise ValueError('HTTPS required')
        opener = build_opener(HTTPSRedirectHandler())
        for attempt in range(3):
            try:
                with opener.open(url, timeout=10) as response:
                    body = response.read(self.MAX_RESPONSE_BYTES + 1)
                if len(body) > self.MAX_RESPONSE_BYTES:
                    raise ValueError('REST response exceeds 8 MiB')
                data = json.loads(body)
                break
            except (URLError, TimeoutError, ConnectionError):
                if attempt==2: raise
                time.sleep(2**attempt)
        if not isinstance(data,list): raise TypeError('Expected list')
        for i in range(0,len(data),500): yield data[i:i+500]
class MockConnector(Connector):
    def batches(self): yield [{'external_id':'mock-1','customer_id':1,'ordered_at':'2025-01-01','product_id':1,'quantity':1,'unit_price':'10.00'}]
