from collections import defaultdict
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from statistics import median

from flask import Blueprint, abort, g, jsonify
from sqlalchemy import func, insert, select, update

from platform_core.database import (
    customers,
    opportunities,
    orders,
    products,
    territories,
)
from platform_core.repository import procedure, procedure_scopes
from platform_core.security import db
from routes.business import customer, revenue, rows, sales, scope
from utils.http import json_object

bp=Blueprint('intelligence',__name__,url_prefix='/api/v1')

def history(cid=None):
    q=sales(customers.c.id.label('customer_id'),orders.c.id.label('order_id'),orders.c.ordered_at,revenue.label('revenue')).group_by(customers.c.id,orders.c.id,orders.c.ordered_at).order_by(orders.c.ordered_at)
    return rows(q.where(customers.c.id==cid) if cid is not None else q)

def profile(records, as_of):
    records=[r for r in records if r['ordered_at']<as_of]
    dates=[r['ordered_at'] for r in records]
    intervals=[(b-a).total_seconds()/86400 for a,b in pairwise(dates) if b>a]
    recent=sum(float(r['revenue']) for r in records if r['ordered_at']>=as_of-timedelta(days=90))
    prior=sum(float(r['revenue']) for r in records if as_of-timedelta(days=180)<=r['ordered_at']<as_of-timedelta(days=90))
    return {'recency_days': (as_of-dates[-1]).days if dates else None,'frequency': len(records),'monetary': sum(float(r['revenue']) for r in records),'median_interval_days': median(intervals) if intervals else None,'recent_revenue': recent,'prior_revenue': prior,'growth': (recent-prior)/prior if prior else None}

@bp.get('/dashboard/revenue-trend')
def trend():
    months=defaultdict(float)
    with db().connect() as connection:
        for territory_id, rep_id in procedure_scopes(connection, g.user):
            for record in procedure(
                connection,
                'sp_revenue_trend',
                territory_id,
                rep_id,
            ):
                months[record['month']] += float(record['revenue'])
    return jsonify(data=[{'month': k,'revenue': v} for k,v in sorted(months.items())])

@bp.get('/territories/compare')
def compare():
    return jsonify(data=rows(sales(customers.c.territory_id,revenue.label('revenue'),func.count(func.distinct(customers.c.id)).label('customers'),func.count(func.distinct(customers.c.sales_rep_id)).label('reps')).group_by(customers.c.territory_id),True))

@bp.get('/territories/<int:id>')
def territory(id):
    result=rows(select(territories).where(territories.c.id==id,territories.c.id.in_(select(customers.c.territory_id).where(scope()))))
    if not result: abort(404)
    return jsonify(data=result[0])

def winbacks():
    candidate_ids = set()
    with db().connect() as connection:
        for territory_id, rep_id in procedure_scopes(connection, g.user):
            candidate_ids.update(
                record['id']
                for record in procedure(
                    connection,
                    'sp_win_back_candidates',
                    territory_id,
                    rep_id,
                    30,
                )
            )
    grouped=defaultdict(list)
    for r in history():
        if r['customer_id'] in candidate_ids:
            grouped[r['customer_id']].append(r)
    result=[]
    for cid,records in grouped.items():
        as_of = datetime.now(timezone.utc).replace(tzinfo=None)
        p=profile(records,as_of); interval=p['median_interval_days']
        if interval and p['recency_days']>max(30,2*interval):
            result.append({'customer_id': cid,'kind': 'win_back','estimated_value': p['monetary']/p['frequency'],'score': min(100,p['recency_days']/interval*20),'reasons': ['Purchase interval exceeds twice historical median']})
    return sorted(result,key=lambda x:x['score'],reverse=True)

@bp.get('/opportunities/win-back')
def winback():
    return jsonify(data=persist_recommendations(winbacks()[:100]))

def expansions():
    from routes.business import join
    q=select(customers.c.id.label('customer_id'),products.c.category_id,revenue.label('revenue')).select_from(join.join(products)).where(scope()).group_by(customers.c.id,products.c.category_id)
    by_customer=defaultdict(dict); by_category=defaultdict(list)
    for r in rows(q):
        by_customer[r['customer_id']][r['category_id']]=float(r['revenue']); by_category[r['category_id']].append(float(r['revenue']))
    result=[]
    for cid, categories in by_customer.items():
        for cat,values in by_category.items():
            typical=median(values); actual=categories.get(cat,0)
            if len(values)>=3 and actual<typical/2:
                result.append({'customer_id': cid,'category_id': cat,'kind': 'cross_sell' if cat not in categories else 'upsell','estimated_value': typical-actual,'score': 50,'reasons': ['Category spending below scoped customer median']})
    return sorted(result,key=lambda x:x['estimated_value'],reverse=True)

def persist_recommendations(recommendations):
    with db().begin() as connection:
        for recommendation in recommendations:
            category_id = recommendation.get('category_id')
            stored_kind = recommendation['kind']
            if category_id is not None:
                stored_kind = f'{stored_kind}:{category_id}'
            existing_id = connection.execute(
                select(opportunities.c.id).where(
                    opportunities.c.customer_id == recommendation['customer_id'],
                    opportunities.c.kind == stored_kind,
                ),
            ).scalar_one_or_none()
            values = {
                'estimated_value': recommendation['estimated_value'],
                'score': recommendation['score'],
                'reasons': recommendation['reasons'],
            }
            if existing_id is None:
                existing_id = connection.execute(
                    insert(opportunities).values(
                        customer_id=recommendation['customer_id'],
                        kind=stored_kind,
                        status='open',
                        **values,
                    ),
                ).inserted_primary_key[0]
            else:
                connection.execute(
                    update(opportunities)
                    .where(opportunities.c.id == existing_id)
                    .values(**values),
                )
            recommendation['id'] = existing_id
    return recommendations

@bp.get('/opportunities/expansion')
def expansion():
    return jsonify(data=persist_recommendations(expansions()[:100]))

@bp.patch('/opportunities/<int:id>')
def change(id):
    status=json_object().get('status')
    if not isinstance(status, str) or status not in {'open','in_progress','won','lost'}: abort(400)
    with db().begin() as c:
        r=c.execute(update(opportunities).where(opportunities.c.id==id,opportunities.c.customer_id.in_(select(customers.c.id).where(scope()))).values(status=status))
        if not r.rowcount: abort(404)
    return jsonify(data={'id':id,'status':status})

@bp.get('/customers/<int:id>/recommended-actions')
def actions(id):
    customer(id)
    recommendations = [
        item
        for item in winbacks() + expansions()
        if item['customer_id'] == id
    ]
    return jsonify(
        data=persist_recommendations(recommendations),
        meta={'method': 'rules', 'external_llm': False},
    )
