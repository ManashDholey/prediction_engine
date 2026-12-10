from flask import Blueprint, abort, g, jsonify
from sqlalchemy import delete, func, insert, select, update

from platform_core.database import (
    audit_logs,
    customers,
    disabled_users,
    refresh_tokens,
    roles,
    territories,
    user_territories,
    users,
)
from platform_core.security import db, hash_password
from utils.http import json_object

bp=Blueprint('admin',__name__,url_prefix='/api/v1/users')
assignments_bp = Blueprint(
    'admin_assignments',
    __name__,
    url_prefix='/api/v1/admin',
)

@bp.before_request
def authorize():
    if g.user['role']!='admin': abort(403)


@assignments_bp.before_request
def authorize_assignments():
    if g.user['role'] != 'admin':
        abort(403)


@bp.get('')
def listing():
    with db().connect() as c: data=[dict(r) for r in c.execute(select(users.c.id,users.c.email,users.c.role_id).order_by(users.c.id).limit(100)).mappings()]
    return jsonify(data=data)
@bp.post('')
def create():
    p=json_object(); password=p.get('password','')
    if not isinstance(password, str) or len(password)<12 or not isinstance(p.get('email'), str) or not p['email']:
        abort(400)
    with db().begin() as c:
        role=c.execute(select(roles.c.id).where(roles.c.name==p.get('role'))).scalar()
        if not role: abort(400)
        id=c.execute(insert(users).values(email=p['email'],password_hash=hash_password(password),role_id=role)).inserted_primary_key[0]
        c.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='user.create',
            details={'target_user_id': id, 'role_id': role},
        ))
    return jsonify(data={'id':id}),201
@bp.get('/<int:id>')
def detail(id):
    with db().connect() as c: r=c.execute(select(users.c.id,users.c.email,users.c.role_id).where(users.c.id==id)).mappings().first()
    if not r: abort(404)
    return jsonify(data=dict(r))
@bp.patch('/<int:id>')
def patch(id):
    p=json_object(); values={}
    if id==g.user['id']: abort(400)
    with db().begin() as c:
        if 'role' in p:
            role=c.execute(select(roles.c.id).where(roles.c.name==p['role'])).scalar()
            if not role: abort(400)
            values['role_id']=role
        if 'email' in p: values['email']=p['email']
        if not values: abort(400)
        if not c.execute(update(users).where(users.c.id==id).values(**values)).rowcount: abort(404)
        c.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='user.update',
            details={'target_user_id': id, 'fields': sorted(values)},
        ))
    return detail(id)
@bp.delete('/<int:id>')
def remove(id):
    if id==g.user['id']: abort(400)
    with db().begin() as c:
        if not c.execute(delete(users).where(users.c.id==id)).rowcount: abort(404)
        c.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='user.delete',
            details={'target_user_id': id},
        ))
    return '',204


@bp.patch('/<int:id>/status')
def set_status(id):
    payload = json_object()
    if not isinstance(payload.get('active'), bool):
        abort(400, description='active must be a boolean')
    if id == g.user['id']:
        abort(400, description='Administrators cannot disable their own account')

    active = payload['active']
    with db().begin() as connection:
        if not connection.execute(
            select(users.c.id).where(users.c.id == id),
        ).first():
            abort(404)
        disabled = connection.execute(
            select(disabled_users.c.user_id).where(
                disabled_users.c.user_id == id,
            ),
        ).first()
        if active and disabled:
            connection.execute(
                delete(disabled_users).where(disabled_users.c.user_id == id),
            )
        elif not active and not disabled:
            connection.execute(insert(disabled_users).values(user_id=id))
        if not active:
            connection.execute(
                update(refresh_tokens)
                .where(
                    refresh_tokens.c.user_id == id,
                    refresh_tokens.c.revoked_at.is_(None),
                )
                .values(revoked_at=func.now()),
            )
        connection.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='user.enable' if active else 'user.disable',
            details={'target_user_id': id},
        ))
    return jsonify(data={'id': id, 'active': active})


@bp.put('/<int:id>/territories')
def assign_territories(id):
    payload = json_object()
    territory_ids = payload.get('territory_ids')
    if (
        not isinstance(territory_ids, list)
        or any(
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
            for value in territory_ids
        )
        or len(set(territory_ids)) != len(territory_ids)
    ):
        abort(400, description='territory_ids must contain unique positive integers')

    with db().begin() as connection:
        target = connection.execute(
            select(users.c.id, roles.c.name.label('role'))
            .join(roles, users.c.role_id == roles.c.id)
            .where(
                users.c.id == id,
                ~select(disabled_users.c.user_id)
                .where(disabled_users.c.user_id == users.c.id)
                .exists(),
            ),
        ).mappings().first()
        if not target:
            abort(404)
        if target['role'] != 'territory_manager':
            abort(400, description='Territories can only be assigned to territory managers')
        existing_ids = set(connection.execute(
            select(territories.c.id).where(territories.c.id.in_(territory_ids)),
        ).scalars()) if territory_ids else set()
        if existing_ids != set(territory_ids):
            abort(400, description='One or more territories do not exist')
        connection.execute(
            delete(user_territories).where(user_territories.c.user_id == id),
        )
        if territory_ids:
            connection.execute(
                insert(user_territories),
                [
                    {'user_id': id, 'territory_id': territory_id}
                    for territory_id in territory_ids
                ],
            )
        connection.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='user.territories.assign',
            details={'target_user_id': id, 'territory_ids': territory_ids},
        ))
    return jsonify(data={'user_id': id, 'territory_ids': territory_ids})


@assignments_bp.put('/customers/<int:id>/assignment')
def assign_customer(id):
    payload = json_object()
    territory_id = payload.get('territory_id')
    sales_rep_id = payload.get('sales_rep_id')
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value <= 0
        for value in (territory_id, sales_rep_id)
    ):
        abort(400, description='territory_id and sales_rep_id must be positive integers')

    with db().begin() as connection:
        if not connection.execute(
            select(customers.c.id).where(customers.c.id == id),
        ).first():
            abort(404)
        if not connection.execute(
            select(territories.c.id).where(territories.c.id == territory_id),
        ).first():
            abort(400, description='Territory does not exist')
        is_sales_rep = connection.execute(
            select(users.c.id)
            .join(roles, users.c.role_id == roles.c.id)
            .where(
                users.c.id == sales_rep_id,
                roles.c.name == 'sales_rep',
                ~select(disabled_users.c.user_id)
                .where(disabled_users.c.user_id == users.c.id)
                .exists(),
            ),
        ).first()
        if not is_sales_rep:
            abort(400, description='sales_rep_id must identify a sales rep')
        connection.execute(
            update(customers)
            .where(customers.c.id == id)
            .values(territory_id=territory_id, sales_rep_id=sales_rep_id),
        )
        connection.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='customer.assignment.update',
            details={
                'customer_id': id,
                'territory_id': territory_id,
                'sales_rep_id': sales_rep_id,
            },
        ))
    return jsonify(data={
        'customer_id': id,
        'territory_id': territory_id,
        'sales_rep_id': sales_rep_id,
    })
