"""Seed an empty development database with deterministic synthetic sales."""

import argparse
import os
import random
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, insert, select

from platform_core.database import (
    customer_visit_locations,
    customers,
    data_sources,
    engine,
    ingestion_errors,
    ingestion_jobs,
    order_items,
    orders,
    product_categories,
    products,
    rep_targets,
    roles,
    territories,
    territory_targets,
    users,
)
from platform_core.security import hash_password
from services.sales_planning import forward_month


def seed(as_of_date=None, *, with_data_errors=False):
    as_of_date = as_of_date or datetime.now(UTC).date()
    password = os.environ.get("SEED_REP_PASSWORD")
    if password is not None and len(password) < 12:
        raise ValueError("SEED_REP_PASSWORD must have at least 12 characters")
    rep_hash = hash_password(password) if password else "disabled-synthetic-account"
    rng = random.Random(42)
    with engine().begin() as c:
        if c.execute(select(func.count()).select_from(customers)).scalar():
            raise RuntimeError("Seed requires empty customer table")
        role = c.execute(select(roles.c.id).where(roles.c.name == "sales_rep")).scalar()
        if role is None:
            role = c.execute(
                insert(roles).values(name="sales_rep")
            ).inserted_primary_key[0]
        ts = [
            c.execute(insert(territories).values(name=n)).inserted_primary_key[0]
            for n in ["Northeast", "Southeast", "Midwest", "Southwest", "West"]
        ]
        reps = [
            c.execute(
                insert(users).values(
                    email=f"rep{i}@example.invalid",
                    password_hash=rep_hash,
                    role_id=role,
                )
            ).inserted_primary_key[0]
            for i in range(70)
        ]
        categories = [
            c.execute(
                insert(product_categories).values(name=name)
            ).inserted_primary_key[0]
            for name in ("Staples", "Accessories", "Services", "Supplies")
        ]
        ps = [
            c.execute(
                insert(products).values(
                    sku=f"S{i}", name=f"Product {i}", category_id=categories[i // 5]
                )
            ).inserted_primary_key[0]
            for i in range(20)
        ]
        target_month = forward_month(as_of_date.replace(day=1))
        c.execute(
            insert(rep_targets),
            [
                {"rep_id": rep_id, "month": target_month, "amount": 45000}
                for rep_id in reps
            ],
        )
        c.execute(
            insert(territory_targets),
            [
                {"territory_id": territory_id, "month": target_month, "amount": 630000}
                for territory_id in ts
            ],
        )
        first_customer = None
        start = datetime.combine(as_of_date, time.min) - timedelta(days=1080)
        for i in range(2000):
            cid = c.execute(
                insert(customers).values(
                    name="Customer 0"
                    if i == 1 and with_data_errors
                    else f"Customer {i}",
                    territory_id=ts[i % 5],
                    sales_rep_id=reps[i % 70],
                )
            ).inserted_primary_key[0]
            if first_customer is None:
                first_customer = cid
            if i % 10:
                c.execute(
                    insert(customer_visit_locations).values(
                        customer_id=cid,
                        latitude=40 + (i % 29) / 1000,
                        longitude=-74 + (i % 31) / 1000,
                        duration_minutes=30,
                    )
                )
            cohort = (i // 5) % 5
            for month in range(36):
                if (cohort == 0 and month >= 28) or (cohort == 3 and month < 33):
                    continue
                frequency = (
                    0.85 if month % 12 in (10, 11) else (0.12 if cohort == 2 else 0.55)
                )
                if rng.random() > frequency:
                    continue
                oid = c.execute(
                    insert(orders).values(
                        external_id=f"seed-{i}-{month}",
                        customer_id=cid,
                        ordered_at=start
                        + timedelta(days=month * 30 + rng.randrange(28)),
                    )
                ).inserted_primary_key[0]
                catalog = ps[:5] if i % 4 == 0 else ps
                quantity = 1 if cohort == 1 and month >= 33 else rng.randrange(4, 10)
                c.execute(
                    insert(order_items).values(
                        order_id=oid,
                        product_id=rng.choice(catalog),
                        quantity=quantity,
                        unit_price=rng.randrange(10, 500),
                    )
                )

        if with_data_errors:
            order_id = c.execute(
                insert(orders).values(
                    customer_id=first_customer,
                    external_id="seed-quality-future",
                    ordered_at=datetime.combine(
                        as_of_date + timedelta(days=2), time.min
                    ),
                )
            ).inserted_primary_key[0]
            c.execute(
                insert(order_items).values(
                    order_id=order_id,
                    product_id=ps[0],
                    quantity=-1,
                    unit_price=25,
                )
            )
            source_id = c.execute(
                insert(data_sources).values(
                    name="Synthetic quality issues",
                    kind="file",
                    config={},
                )
            ).inserted_primary_key[0]
            job_id = c.execute(
                insert(ingestion_jobs).values(
                    source_id=source_id,
                    status="failed",
                    details={"accepted": 0, "failed": 1},
                )
            ).inserted_primary_key[0]
            c.execute(
                insert(ingestion_errors).values(
                    job_id=job_id,
                    row_number=1,
                    message="Invalid fields: quantity, unit_price",
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of-date", type=date.fromisoformat)
    parser.add_argument(
        "--with-data-errors", action="store_true", help="Add synthetic quality problems"
    )
    args = parser.parse_args()
    seed(args.as_of_date, with_data_errors=args.with_data_errors)
