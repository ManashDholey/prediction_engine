from flask import Blueprint, jsonify, request, g, abort
from sqlalchemy import select, insert, update, delete
from werkzeug.security import generate_password_hash
from platform_core.database import users, roles
from platform_core.security import db
bp=Blueprint('admin',__name__,url_prefix='/api/v1/users')
@bp.before_request
def authorize():
    if g.user['role']!='admin': abort(403)
@bp.get('')
def listing():
    with db().connect() as c: data=[dict(r) for r in c.execute(select(users.c.id,users.c.email,users.c.role_id).order_by(users.c.id).limit(100)).mappings()]
    return jsonify(data=data)
@bp.post('')
def create():
    p=request.get_json(); password=p.get('password','')
    if len(password)<12 or not p.get('email'): abort(400)
    with db().begin() as c:
        role=c.execute(select(roles.c.id).where(roles.c.name==p.get('role'))).scalar()
        if not role: abort(400)
        id=c.execute(insert(users).values(email=p['email'],password_hash=generate_password_hash(password),role_id=role)).inserted_primary_key[0]
    return jsonify(data={'id':id}),201
@bp.get('/<int:id>')
def detail(id):
    with db().connect() as c: r=c.execute(select(users.c.id,users.c.email,users.c.role_id).where(users.c.id==id)).mappings().first()
    if not r: abort(404)
    return jsonify(data=dict(r))
@bp.patch('/<int:id>')
def patch(id):
    p=request.get_json(); values={}
    if id==g.user['id']: abort(400)
    with db().begin() as c:
        if 'role' in p:
            role=c.execute(select(roles.c.id).where(roles.c.name==p['role'])).scalar()
            if not role: abort(400)
            values['role_id']=role
        if 'email' in p: values['email']=p['email']
        if not values: abort(400)
        if not c.execute(update(users).where(users.c.id==id).values(**values)).rowcount: abort(404)
    return detail(id)
@bp.delete('/<int:id>')
def remove(id):
    if id==g.user['id']: abort(400)
    with db().begin() as c:
        if not c.execute(delete(users).where(users.c.id==id)).rowcount: abort(404)
    return '',204
