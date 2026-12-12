import csv
import io

from flask import Blueprint, Response, abort, g, jsonify
from sqlalchemy import insert, select

from platform_core.database import customers, reports
from platform_core.security import db
from routes.business import revenue, rows, sales, scope

bp=Blueprint('reports',__name__,url_prefix='/api/v1/reports')
@bp.post('')
def create():
    data=rows(sales(customers.c.id,customers.c.name,revenue.label('revenue')).group_by(customers.c.id,customers.c.name))
    snapshot=[{'id': r['id'],'name': r['name'],'revenue': str(r['revenue'])} for r in data]
    with db().begin() as c:
        id=c.execute(insert(reports).values(user_id=g.user['id'],status='completed',parameters={'rows':snapshot})).inserted_primary_key[0]
    return jsonify(data={'id':id,'status':'completed'}),201

def get(id):
    with db().connect() as c:
        r=c.execute(select(reports).where(reports.c.id==id,reports.c.user_id==g.user['id'])).mappings().first()
        if not r:
            abort(404)
        # A stored export is indivisible. Reject stale snapshots after reassignment.
        customer_ids = {row["id"] for row in r["parameters"]["rows"]}
        authorized = set(c.scalars(select(customers.c.id).where(scope())))
        if not customer_ids.issubset(authorized):
            abort(404)
    return r
@bp.get('/<int:id>')
def detail(id):
    r=get(id); return jsonify(data={'id':id,'status':r['status']})
@bp.get('/<int:id>/download')
def download(id):
    r=get(id); out=io.StringIO(); writer=csv.DictWriter(out,fieldnames=['id','name','revenue']); writer.writeheader()
    for row in r['parameters']['rows']:
        row=dict(row); name=row['name']; row['name']="'"+name if name.lstrip().startswith(('=','+','-','@')) else name; writer.writerow(row)
    return Response(out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename=report-{id}.csv'})
