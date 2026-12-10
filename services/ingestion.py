from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError

from platform_core.database import (
    ingestion_errors,
    ingestion_jobs,
    order_items,
    orders,
    sales_returns,
)


class SalesRow(BaseModel):
    external_id:str=Field(min_length=1,max_length=255)
    customer_id:int=Field(gt=0)
    ordered_at:datetime
    product_id:int=Field(gt=0)
    quantity:int=Field(gt=0)
    unit_price:Decimal=Field(ge=0,max_digits=18,decimal_places=2)


class ReturnRow(BaseModel):
    external_id: str = Field(min_length=1, max_length=255)
    original_external_id: str = Field(min_length=1, max_length=255)
    product_id: int = Field(gt=0)
    returned_at: datetime
    quantity: int = Field(gt=0)
    refund_amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


def ingest(engine,job,connector):
    accepted = failed = row_number = 0
    try:
        for batch in connector.batches():
            for raw in batch:
                row_number += 1
                try:
                    record_type = raw.get('record_type', 'sale')
                    if record_type == 'sale':
                        row = SalesRow(**raw)
                    elif record_type == 'return':
                        row = ReturnRow(**raw)
                    else:
                        raise ValueError('record_type must be sale or return')
                except ValidationError as error:
                    failed += 1
                    fields = sorted({
                        str(item['loc'][0])
                        for item in error.errors(include_input=False)
                        if item.get('loc')
                    })
                    message = 'Invalid fields: ' + ', '.join(fields)
                    with engine.begin() as c:
                        c.execute(insert(ingestion_errors).values(
                            job_id=job,
                            row_number=row_number,
                            message=message,
                        ))
                    continue
                except ValueError as error:
                    failed += 1
                    with engine.begin() as c:
                        c.execute(insert(ingestion_errors).values(
                            job_id=job,
                            row_number=row_number,
                            message=str(error),
                        ))
                    continue
                try:
                    with engine.begin() as c:
                        if record_type == 'sale':
                            oid = c.execute(
                                select(orders.c.id)
                                .where(orders.c.external_id == row.external_id)
                                .with_for_update(),
                            ).scalar()
                            if oid is None:
                                oid = c.execute(
                                    insert(orders).values(
                                        external_id=row.external_id,
                                        customer_id=row.customer_id,
                                        ordered_at=row.ordered_at,
                                    ),
                                ).inserted_primary_key[0]
                            else:
                                c.execute(
                                    update(orders)
                                    .where(orders.c.id == oid)
                                    .values(
                                        customer_id=row.customer_id,
                                        ordered_at=row.ordered_at,
                                    ),
                                )
                            item = c.execute(
                                select(order_items.c.id)
                                .where(
                                    order_items.c.order_id == oid,
                                    order_items.c.product_id == row.product_id,
                                )
                                .with_for_update(),
                            ).scalar()
                            returned = c.execute(
                                select(
                                    func.coalesce(func.sum(sales_returns.c.quantity), 0),
                                    func.coalesce(func.sum(sales_returns.c.refund_amount), 0),
                                ).where(
                                    sales_returns.c.order_id == oid,
                                    sales_returns.c.product_id == row.product_id,
                                ),
                            ).one()
                            if returned[0] > row.quantity or returned[1] > row.quantity * row.unit_price:
                                raise ValueError('Sale update would invalidate recorded returns')
                            values = {'quantity': row.quantity, 'unit_price': row.unit_price}
                            if item is None:
                                c.execute(
                                    insert(order_items).values(
                                        order_id=oid,
                                        product_id=row.product_id,
                                        **values,
                                    ),
                                )
                            else:
                                c.execute(
                                    update(order_items)
                                    .where(order_items.c.id == item)
                                    .values(**values),
                                )
                        else:
                            oid = c.execute(
                                select(orders.c.id)
                                .where(orders.c.external_id == row.original_external_id)
                                .with_for_update(),
                            ).scalar()
                            if oid is None:
                                raise ValueError('Referenced sale was not found')
                            item = c.execute(
                                select(order_items.c.quantity, order_items.c.unit_price)
                                .where(
                                    order_items.c.order_id == oid,
                                    order_items.c.product_id == row.product_id,
                                )
                                .with_for_update(),
                            ).first()
                            if item is None:
                                raise ValueError('Referenced sale item was not found')
                            existing = c.execute(
                                select(sales_returns.c.id)
                                .where(
                                    sales_returns.c.external_id == row.external_id,
                                    sales_returns.c.product_id == row.product_id,
                                )
                                .with_for_update(),
                            ).scalar()
                            totals = select(
                                func.coalesce(func.sum(sales_returns.c.quantity), 0),
                                func.coalesce(func.sum(sales_returns.c.refund_amount), 0),
                            ).where(
                                sales_returns.c.order_id == oid,
                                sales_returns.c.product_id == row.product_id,
                            )
                            if existing is not None:
                                totals = totals.where(sales_returns.c.id != existing)
                            returned = c.execute(totals).one()
                            if returned[0] + row.quantity > item.quantity:
                                raise ValueError('Return quantity exceeds the quantity sold')
                            if returned[1] + row.refund_amount > item.quantity * item.unit_price:
                                raise ValueError('Refund exceeds the amount sold')
                            values = {
                                'order_id': oid,
                                'product_id': row.product_id,
                                'returned_at': row.returned_at,
                                'quantity': row.quantity,
                                'refund_amount': row.refund_amount,
                            }
                            if existing is None:
                                c.execute(
                                    insert(sales_returns).values(
                                        external_id=row.external_id,
                                        **values,
                                    ),
                                )
                            else:
                                c.execute(
                                    update(sales_returns)
                                    .where(sales_returns.c.id == existing)
                                    .values(**values),
                                )
                    accepted+=1
                except ValueError as error:
                    failed += 1
                    with engine.begin() as c:
                        c.execute(insert(ingestion_errors).values(
                            job_id=job,
                            row_number=row_number,
                            message=str(error),
                        ))
                except IntegrityError:
                    failed+=1
                    with engine.begin() as c:
                        c.execute(insert(ingestion_errors).values(
                            job_id=job,
                            row_number=row_number,
                            message='Database constraint violation',
                        ))
    except Exception as error:
        with engine.begin() as c:
            c.execute(update(ingestion_jobs).where(
                ingestion_jobs.c.id==job,
            ).values(
                status='failed',
                details={
                    'accepted': accepted,
                    'failed': failed,
                    'error': type(error).__name__,
                },
            ))
        raise
    status = 'completed_with_errors' if failed else 'completed'
    with engine.begin() as c:
        c.execute(update(ingestion_jobs).where(
            ingestion_jobs.c.id==job,
        ).values(
            status=status,
            details={'accepted': accepted, 'failed': failed},
        ))
