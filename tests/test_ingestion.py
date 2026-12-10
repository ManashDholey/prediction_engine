

from sqlalchemy import create_engine, insert, select

from platform_core.database import (
    data_sources,
    ingestion_errors,
    ingestion_jobs,
    metadata,
    order_items,
    orders,
)
from services.ingestion import ingest


class FixtureConnector:
    def batches(self):
        yield [
            {
                'external_id': 'synthetic-order',
                'customer_id': 1,
                'ordered_at': '2025-01-01T00:00:00',
                'product_id': 1,
                'quantity': 1,
                'unit_price': '10.00',
            },
            {'external_id': '', 'customer_id': -1},
            {
                'external_id': 'synthetic-order',
                'customer_id': 1,
                'ordered_at': '2025-01-01T00:00:00',
                'product_id': 1,
                'quantity': 3,
                'unit_price': '10.00',
            },
        ]


def test_ingestion_is_idempotent_and_reports_bad_rows():
    database = create_engine('sqlite://')
    metadata.create_all(database)
    with database.begin() as connection:
        source_id = connection.execute(
            insert(data_sources).values(name='synthetic', kind='csv', config={}),
        ).inserted_primary_key[0]
        job_id = connection.execute(
            insert(ingestion_jobs).values(source_id=source_id, status='running'),
        ).inserted_primary_key[0]

    ingest(database, job_id, FixtureConnector())

    with database.connect() as connection:
        order_rows = connection.execute(select(orders)).mappings().all()
        item_rows = connection.execute(select(order_items)).mappings().all()
        errors = connection.execute(select(ingestion_errors)).mappings().all()
        job = connection.execute(
            select(ingestion_jobs).where(ingestion_jobs.c.id == job_id),
        ).mappings().one()

    assert len(order_rows) == 1
    assert len(item_rows) == 1
    assert item_rows[0]['quantity'] == 3
    assert len(errors) == 1
    assert errors[0]['row_number'] == 2
    assert job['status'] == 'completed_with_errors'
    assert job['details'] == {'accepted': 2, 'failed': 1}
