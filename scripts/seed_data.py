"""Seed an empty development database with deterministic synthetic sales."""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, insert, select

from platform_core.database import (
    customers,
    engine,
    order_items,
    orders,
    product_categories,
    products,
    roles,
    territories,
    users,
)


def seed():
    rng=random.Random(42)
    with engine().begin() as c:
        if c.execute(select(func.count()).select_from(customers)).scalar(): raise RuntimeError('Seed requires empty customer table')
        role=c.execute(select(roles.c.id).where(roles.c.name=='sales_rep')).scalar()
        if role is None: role=c.execute(insert(roles).values(name='sales_rep')).inserted_primary_key[0]
        ts=[c.execute(insert(territories).values(name=n)).inserted_primary_key[0] for n in ['Northeast','Southeast','Midwest','Southwest','West']]
        reps=[c.execute(insert(users).values(email=f'rep{i}@example.invalid',password_hash='disabled-synthetic-account',role_id=role)).inserted_primary_key[0] for i in range(70)]
        cat=c.execute(insert(product_categories).values(name='Synthetic products')).inserted_primary_key[0]
        ps=[c.execute(insert(products).values(sku=f'S{i}',name=f'Product {i}',category_id=cat)).inserted_primary_key[0] for i in range(20)]
        start=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=1095)
        for i in range(2000):
            cid=c.execute(insert(customers).values(name=f'Customer {i}',territory_id=ts[i%5],sales_rep_id=reps[i%70])).inserted_primary_key[0]
            for month in range(36 if i%5 else 24):
                if rng.random()>(.85 if month%12 in (10,11) else .45): continue
                oid=c.execute(insert(orders).values(external_id=f'seed-{i}-{month}',customer_id=cid,ordered_at=start+timedelta(days=month*30+rng.randrange(28)))).inserted_primary_key[0]
                c.execute(insert(order_items).values(order_id=oid,product_id=rng.choice(ps),quantity=rng.randrange(1,10),unit_price=rng.randrange(10,500)))
if __name__=='__main__': seed()
