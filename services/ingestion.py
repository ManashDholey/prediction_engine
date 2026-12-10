from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field
from sqlalchemy import select,insert,update
from platform_core.database import orders,order_items,ingestion_jobs,ingestion_errors
class SalesRow(BaseModel):
    external_id:str=Field(min_length=1,max_length=255)
    customer_id:int=Field(gt=0)
    ordered_at:datetime
    product_id:int=Field(gt=0)
    quantity:int=Field(gt=0)
    unit_price:Decimal=Field(ge=0,max_digits=18,decimal_places=2)
def ingest(engine,job,connector):
    accepted=failed=0
    try:
        for batch in connector.batches():
            for raw in batch:
                try:
                    row=SalesRow(**raw)
                    with engine.begin() as c:
                        oid=c.execute(select(orders.c.id).where(orders.c.external_id==row.external_id).with_for_update()).scalar()
                        if oid is None: oid=c.execute(insert(orders).values(external_id=row.external_id,customer_id=row.customer_id,ordered_at=row.ordered_at)).inserted_primary_key[0]
                        else:
                            c.execute(update(orders).where(orders.c.id==oid).values(customer_id=row.customer_id,ordered_at=row.ordered_at))
                        item=c.execute(select(order_items.c.id).where(order_items.c.order_id==oid,order_items.c.product_id==row.product_id)).scalar()
                        values=dict(quantity=row.quantity,unit_price=row.unit_price)
                        if item is None: c.execute(insert(order_items).values(order_id=oid,product_id=row.product_id,**values))
                        else: c.execute(update(order_items).where(order_items.c.id==item).values(**values))
                    accepted+=1
                except Exception:
                    failed+=1
                    with engine.begin() as c: c.execute(insert(ingestion_errors).values(job_id=job,row_number=accepted+failed,message='Invalid or conflicting sales row'))
        status='completed_with_errors' if failed else 'completed'
    except Exception: status='failed'
    with engine.begin() as c: c.execute(update(ingestion_jobs).where(ingestion_jobs.c.id==job).values(status=status,details={'accepted':accepted,'failed':failed}))
