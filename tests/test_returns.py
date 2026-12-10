from sqlalchemy import create_engine, func, insert, select

from platform_core.database import (
    customers,
    data_sources,
    ingestion_errors,
    ingestion_jobs,
    metadata,
    order_items,
    orders,
    sales_returns,
)
from routes.business import join, revenue
from services.ingestion import ingest


class FixtureConnector:
    def __init__(self, rows):
        self.rows = rows

    def batches(self):
        yield self.rows


def create_job(database, rows):
    with database.begin() as connection:
        source_id = connection.execute(
            insert(data_sources).values(
                name=f'synthetic-{connection.execute(select(func.count()).select_from(data_sources)).scalar_one()}',
                kind='csv',
                config={},
            ),
        ).inserted_primary_key[0]
        job_id = connection.execute(
            insert(ingestion_jobs).values(source_id=source_id, status='running'),
        ).inserted_primary_key[0]
    ingest(database, job_id, FixtureConnector(rows))
    return job_id


def test_returns_are_idempotent_and_deducted_in_net_revenue():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        connection.execute(
            insert(customers).values(
                name='Synthetic customer',
                territory_id=1,
                sales_rep_id=1,
            ),
        )

    rows = [
        {
            'record_type': 'sale',
            'external_id': 'sale-1',
            'customer_id': 1,
            'ordered_at': '2026-01-31T23:00:00',
            'product_id': 1,
            'quantity': 2,
            'unit_price': '10.00',
        },
        {
            'record_type': 'return',
            'external_id': 'return-1',
            'original_external_id': 'sale-1',
            'product_id': 1,
            'returned_at': '2026-02-01T01:00:00',
            'quantity': 1,
            'refund_amount': '10.00',
        },
    ]
    create_job(database, rows)
    create_job(database, rows)

    with database.connect() as connection:
        order_count = connection.execute(
            select(func.count()).select_from(orders),
        ).scalar_one()
        item_count = connection.execute(
            select(func.count()).select_from(order_items),
        ).scalar_one()
        return_rows = connection.execute(
            select(sales_returns),
        ).mappings().all()
        net_revenue = connection.execute(
            select(revenue.label('revenue'))
            .select_from(join)
            .where(customers.c.id == 1),
        ).scalar_one()
        errors = connection.execute(
            select(func.count()).select_from(ingestion_errors),
        ).scalar_one()
        job_statuses = connection.execute(
            select(ingestion_jobs.c.status).order_by(ingestion_jobs.c.id),
        ).scalars().all()

    assert order_count == 1
    assert item_count == 1
    assert len(return_rows) == 1
    assert str(return_rows[0]['returned_at']).startswith('2026-02-01')
    assert net_revenue == 10
    assert errors == 0
    assert job_statuses == ['completed', 'completed']


def test_return_cannot_exceed_sold_quantity():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    rows = [
        {
            'record_type': 'sale',
            'external_id': 'sale-1',
            'customer_id': 1,
            'ordered_at': '2026-01-01T00:00:00',
            'product_id': 1,
            'quantity': 1,
            'unit_price': '10.00',
        },
        {
            'record_type': 'return',
            'external_id': 'return-1',
            'original_external_id': 'sale-1',
            'product_id': 1,
            'returned_at': '2026-02-01T00:00:00',
            'quantity': 2,
            'refund_amount': '20.00',
        },
    ]

    job_id = create_job(database, rows)

    with database.connect() as connection:
        return_count = connection.execute(
            select(func.count()).select_from(sales_returns),
        ).scalar_one()
        error = connection.execute(
            select(ingestion_errors.c.message)
            .where(ingestion_errors.c.job_id == job_id),
        ).scalar_one()
        status = connection.execute(
            select(ingestion_jobs.c.status)
            .where(ingestion_jobs.c.id == job_id),
        ).scalar_one()

    assert return_count == 0
    assert error == 'Return quantity exceeds the quantity sold'
    assert status == 'completed_with_errors'
