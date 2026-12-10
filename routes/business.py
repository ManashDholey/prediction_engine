from flask import Blueprint, jsonify, request, g, abort
from sqlalchemy import select, func, and_, true
from platform_core.database import customers, territories, user_territories, orders, order_items, products, opportunities
from platform_core.security import db
bp=Blueprint('business',__name__,url_prefix='/api/v1')
def scope():
    if g.user['role'] in {'admin','analyst'}: return true()
    if g.user['role']=='sales_rep': return customers.c.sales_rep_id==g.user['id']
    return customers.c.territory_id.in_(select(user_territories.c.territory_id).where(user_territories.c.user_id==g.user['id']))
def rows(q,paged=False):
    if paged:
        limit=min(100,max(1,int(request.args.get('limit',20)))); offset=max(0,int(request.args.get('offset',0))); q=q.limit(limit).offset(offset)
    with db().connect() as c: return [dict(r) for r in c.execute(q).mappings()]
def customer(id):
    r=rows(select(customers).where(scope(),customers.c.id==id))
    if not r: abort(404)
    return r[0]
@bp.get('/customers')
def customer_list(): return jsonify(data=rows(select(customers).where(scope()).order_by(customers.c.id),True))
@bp.get('/customers/<int:id>')
def customer_detail(id): return jsonify(data=customer(id))
@bp.get('/customers/<int:id>/purchase-history')
def purchases(id):
    customer(id); return jsonify(data=rows(select(orders).where(orders.c.customer_id==id).order_by(orders.c.ordered_at.desc()),True))
@bp.get('/territories')
def territory_list():
    q=select(territories)
    if g.user['role']=='territory_manager': q=q.where(territories.c.id.in_(select(user_territories.c.territory_id).where(user_territories.c.user_id==g.user['id'])))
    elif g.user['role']=='sales_rep': q=q.where(territories.c.id.in_(select(customers.c.territory_id).where(scope())))
    return jsonify(data=rows(q.order_by(territories.c.id),True))
join=customers.join(orders).join(order_items)
revenue=func.coalesce(func.sum(order_items.c.quantity*order_items.c.unit_price),0)
def sales(*cols): return select(*cols).select_from(join).where(scope())
@bp.get('/dashboard/summary')
def summary(): return jsonify(data=rows(sales(revenue.label('revenue'),func.count(func.distinct(orders.c.id)).label('orders'),func.count(func.distinct(customers.c.id)).label('customers')))[0])
@bp.get('/dashboard/top-customers')
def top_customers(): return jsonify(data=rows(sales(customers.c.id,customers.c.name,revenue.label('revenue')).group_by(customers.c.id,customers.c.name).order_by(revenue.desc()),True))
@bp.get('/dashboard/top-products')
def top_products(): return jsonify(data=rows(select(products.c.id,products.c.name,revenue.label('revenue')).select_from(join.join(products)).where(scope()).group_by(products.c.id,products.c.name).order_by(revenue.desc()),True))
@bp.get('/customers/<int:id>/insights')
def insights(id):
    customer(id); return jsonify(data=rows(sales(revenue.label('revenue'),func.count(func.distinct(orders.c.id)).label('frequency'),func.max(orders.c.ordered_at).label('last_purchase')).where(customers.c.id==id))[0])
@bp.get('/territories/<int:id>/performance')
def performance(id): return jsonify(data=rows(sales(customers.c.territory_id,revenue.label('revenue')).where(customers.c.territory_id==id).group_by(customers.c.territory_id)))
