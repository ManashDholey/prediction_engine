from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import func, select, true

from platform_core.database import (
    customers,
    order_items,
    orders,
    products,
    sales_returns,
    territories,
    user_territories,
)
from platform_core.repository import procedure, procedure_scopes
from platform_core.security import db

bp=Blueprint('business',__name__,url_prefix='/api/v1')
def scope():
    if g.user['role'] in {'admin','analyst'}: return true()
    if g.user['role']=='sales_rep': return customers.c.sales_rep_id==g.user['id']
    return customers.c.territory_id.in_(select(user_territories.c.territory_id).where(user_territories.c.user_id==g.user['id']))
def rows(q,paged=False):
    if paged:
        try:
            limit = int(request.args.get('limit', 20))
            offset = int(request.args.get('offset', 0))
        except ValueError:
            abort(400, description='limit and offset must be integers')
        if not 1 <= limit <= 100 or offset < 0:
            abort(400, description='limit must be 1-100 and offset must be nonnegative')
        q=q.limit(limit).offset(offset)
    with db().connect() as c: return [dict(r) for r in c.execute(q).mappings()]
def customer(id):
    r=rows(select(customers).where(scope(),customers.c.id==id))
    if not r: abort(404)
    return r[0]
@bp.get('/customers')
def customer_list():
    query = select(customers).where(scope())
    for argument, column in (
        ('territory_id', customers.c.territory_id),
        ('sales_rep_id', customers.c.sales_rep_id),
    ):
        value = request.args.get(argument)
        if value is not None:
            try:
                identifier = int(value)
            except ValueError:
                abort(400, description=f'{argument} must be an integer')
            if identifier <= 0:
                abort(400, description=f'{argument} must be positive')
            query = query.where(column == identifier)
    name = request.args.get('name')
    if name:
        query = query.where(customers.c.name.ilike(f'%{name}%'))
    sort_options = {
        'id': customers.c.id,
        'name': customers.c.name,
        'territory_id': customers.c.territory_id,
        'sales_rep_id': customers.c.sales_rep_id,
    }
    sort_by = request.args.get('sort_by', 'id')
    sort_order = request.args.get('sort_order', 'asc').lower()
    if sort_by not in sort_options or sort_order not in {'asc', 'desc'}:
        abort(400, description='Unsupported customer sorting option')
    sort_column = sort_options[sort_by]
    query = query.order_by(
        sort_column.desc() if sort_order == 'desc' else sort_column.asc(),
    )
    return jsonify(data=rows(query, True))
@bp.get('/customers/<int:id>')
def customer_detail(id): return jsonify(data=customer(id))
@bp.get('/customers/<int:id>/purchase-history')
def purchases(id):
    record = customer(id)
    if g.user['role'] == 'sales_rep':
        territory_id, rep_id = 0, g.user['id']
    else:
        territory_id, rep_id = record['territory_id'], 0
    with db().connect() as connection:
        result = procedure(
            connection,
            'sp_customer_purchase_pattern',
            id,
            territory_id,
            rep_id,
        )
    return jsonify(data=result)
@bp.get('/territories')
def territory_list():
    q=select(territories)
    if g.user['role']=='territory_manager': q=q.where(territories.c.id.in_(select(user_territories.c.territory_id).where(user_territories.c.user_id==g.user['id'])))
    elif g.user['role']=='sales_rep': q=q.where(territories.c.id.in_(select(customers.c.territory_id).where(scope())))
    return jsonify(data=rows(q.order_by(territories.c.id),True))
join=customers.join(orders).join(order_items)
refunds = (
    select(func.coalesce(func.sum(sales_returns.c.refund_amount), 0))
    .where(
        sales_returns.c.order_id == orders.c.id,
        sales_returns.c.product_id == order_items.c.product_id,
    )
    .correlate(orders, order_items)
    .scalar_subquery()
)
revenue=func.coalesce(
    func.sum(order_items.c.quantity * order_items.c.unit_price - refunds),
    0,
)
def sales(*cols): return select(*cols).select_from(join).where(scope())
@bp.get('/dashboard/summary')
def summary():
    totals = {'revenue': 0, 'orders': 0, 'customers': 0}
    with db().connect() as connection:
        for territory_id, rep_id in procedure_scopes(connection, g.user):
            result = procedure(
                connection,
                'sp_dashboard_summary',
                territory_id,
                rep_id,
            )
            if result:
                for key in totals:
                    totals[key] += result[0][key]
    return jsonify(data=totals)
@bp.get('/dashboard/top-customers')
def top_customers(): return jsonify(data=rows(sales(customers.c.id,customers.c.name,revenue.label('revenue')).group_by(customers.c.id,customers.c.name).order_by(revenue.desc()),True))
@bp.get('/dashboard/top-products')
def top_products(): return jsonify(data=rows(select(products.c.id,products.c.name,revenue.label('revenue')).select_from(join.join(products)).where(scope()).group_by(products.c.id,products.c.name).order_by(revenue.desc()),True))
@bp.get('/customers/<int:id>/insights')
def insights(id):
    customer(id); return jsonify(data=rows(sales(revenue.label('revenue'),func.count(func.distinct(orders.c.id)).label('frequency'),func.max(orders.c.ordered_at).label('last_purchase')).where(customers.c.id==id))[0])
@bp.get('/territories/<int:id>/performance')
def performance(id):
    with db().connect() as connection:
        if g.user['role'] == 'territory_manager':
            allowed = {territory_id for territory_id, _ in procedure_scopes(connection, g.user)}
            if id not in allowed:
                abort(404)
        rep_id = g.user['id'] if g.user['role'] == 'sales_rep' else 0
        result = procedure(
            connection,
            'sp_territory_performance',
            id,
            rep_id,
        )
    return jsonify(data=[row for row in result if row['territory_id'] == id])
