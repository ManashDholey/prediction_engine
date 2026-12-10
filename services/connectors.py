"""Allowlisted data adapters; remote connection secrets are deployment configuration."""
import os,json,time
from abc import ABC,abstractmethod
import pandas as pd
from sqlalchemy import create_engine,text
from urllib.request import urlopen
class Connector(ABC):
    @abstractmethod
    def batches(self): ...
class FileConnector(Connector):
    def __init__(self,file,kind): self.file=file; self.kind=kind
    def batches(self):
        if self.kind=='csv':
            for frame in pd.read_csv(self.file,chunksize=500): yield frame.to_dict('records')
        else:
            frame=pd.read_excel(self.file)
            for i in range(0,len(frame),500): yield frame.iloc[i:i+500].to_dict('records')
class MySQLConnector(Connector):
    def batches(self):
        engine=create_engine(os.environ['SOURCE_MYSQL_URL'])
        try:
            with engine.connect() as c:
                for frame in pd.read_sql(text('SELECT external_id, customer_id, ordered_at, product_id, quantity, unit_price FROM sales_export'),c,chunksize=500): yield frame.to_dict('records')
        finally: engine.dispose()
class RESTConnector(Connector):
    def batches(self):
        url=os.environ['SOURCE_REST_URL']
        if not url.startswith('https://'): raise ValueError('HTTPS required')
        for attempt in range(3):
            try:
                with urlopen(url,timeout=10) as r: data=json.loads(r.read(8*1024*1024+1))
                break
            except OSError:
                if attempt==2: raise
                time.sleep(2**attempt)
        if not isinstance(data,list): raise ValueError('Expected list')
        for i in range(0,len(data),500): yield data[i:i+500]
class MockConnector(Connector):
    def batches(self): yield [{'external_id':'mock-1','customer_id':1,'ordered_at':'2025-01-01','product_id':1,'quantity':1,'unit_price':'10.00'}]
