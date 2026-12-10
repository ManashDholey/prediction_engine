import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import delete, insert, select, update
from werkzeug.security import check_password_hash

from platform_core.database import (
    audit_logs,
    disabled_users,
    refresh_tokens,
    revoked_access_tokens,
    roles,
    users,
)
from utils.http import json_object

bp=Blueprint('auth',__name__,url_prefix='/api/v1/auth')
password_hasher = PasswordHasher()


def hash_password(password):
    return password_hasher.hash(password)


def verify_password(password_hash, password):
    if password_hash.startswith('$argon2'):
        try:
            return password_hasher.verify(password_hash, password)
        except (InvalidHashError, VerifyMismatchError):
            return False
    return check_password_hash(password_hash, password)


def db(): return current_app.extensions['database']
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def identity(c,uid):
    disabled = select(disabled_users.c.user_id).where(
        disabled_users.c.user_id == users.c.id,
    ).exists()
    return c.execute(
        select(users.c.id,users.c.email,roles.c.name.label('role'))
        .join(roles,users.c.role_id==roles.c.id)
        .where(users.c.id==uid, ~disabled),
    ).mappings().first()
def issue(c,uid):
    now=datetime.now(timezone.utc); token=secrets.token_urlsafe(48)
    c.execute(insert(refresh_tokens).values(user_id=uid,token_hash=digest(token),expires_at=(now+timedelta(days=7)).replace(tzinfo=None)))
    return {'access_token': jwt.encode({'sub':str(uid),'exp':now+timedelta(minutes=15),'iat':now,'type':'access'},current_app.config['JWT_SECRET'],algorithm='HS256'),'refresh_token': token}
@bp.post('/login')
def login():
    p=json_object()
    email, password = p.get('email'), p.get('password')
    if not isinstance(email, str) or not isinstance(password, str):
        abort(400, description='email and password are required')
    with db().connect() as c:
        u=c.execute(select(users).where(users.c.email==email)).mappings().first()
        is_disabled = u is not None and c.execute(
            select(disabled_users.c.user_id).where(
                disabled_users.c.user_id == u['id'],
            ),
        ).first() is not None
    if not u or is_disabled or not verify_password(u['password_hash'], password):
        with db().begin() as c:
            c.execute(insert(audit_logs).values(action='auth.login_failed'))
        abort(401)
    with db().begin() as c:
        if not u['password_hash'].startswith('$argon2'):
            c.execute(
                update(users)
                .where(users.c.id == u['id'])
                .values(password_hash=hash_password(password)),
            )
        tokens = issue(c, u['id'])
        c.execute(insert(audit_logs).values(
            user_id=u['id'],
            action='auth.login',
        ))
    return jsonify(data=tokens)
@bp.post('/refresh')
def refresh():
    payload = json_object()
    token = payload.get('refresh_token')
    if not isinstance(token, str):
        abort(400, description='refresh_token is required')
    with db().begin() as c:
        r=c.execute(select(refresh_tokens).where(refresh_tokens.c.token_hash==digest(token)).with_for_update()).mappings().first()
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        disabled = r is not None and c.execute(
            select(disabled_users.c.user_id).where(
                disabled_users.c.user_id == r['user_id'],
            ),
        ).first() is not None
        if not r or disabled or r['revoked_at'] or r['expires_at']<=now: abort(401)
        c.execute(update(refresh_tokens).where(refresh_tokens.c.id==r['id']).values(revoked_at=now))
        tokens=issue(c,r['user_id'])
        c.execute(insert(audit_logs).values(
            user_id=r['user_id'],
            action='auth.refresh',
        ))
    return jsonify(data=tokens)
@bp.post('/logout')
def logout():
    payload = json_object()
    token = payload.get('refresh_token')
    if not isinstance(token, str):
        abort(400, description='refresh_token is required')
    with db().begin() as c:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        c.execute(
            delete(revoked_access_tokens).where(
                revoked_access_tokens.c.expires_at <= now,
            ),
        )
        c.execute(insert(revoked_access_tokens).values(
            token_hash=digest(g.access_token),
            expires_at=g.access_token_expires_at,
        ))
        c.execute(update(refresh_tokens).where(refresh_tokens.c.user_id==g.user['id'],refresh_tokens.c.token_hash==digest(token)).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        c.execute(insert(audit_logs).values(
            user_id=g.user['id'],
            action='auth.logout',
        ))
    return '',204
@bp.get('/me')
def me(): return jsonify(data=dict(g.user))
def protect():
    if request.endpoint in {'health','api_health','ready','auth.login','auth.refresh'}: return
    if not request.endpoint: return
    try:
        scheme,token=request.headers.get('Authorization','').split(' ',1)
        if scheme.lower()!='bearer': abort(401)
        claims=jwt.decode(token,current_app.config['JWT_SECRET'],algorithms=['HS256'],options={'require':['exp','sub','iat']})
        if claims.get('type')!='access': abort(401)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        g.access_token = token
        g.access_token_expires_at = datetime.fromtimestamp(
            claims['exp'],
            timezone.utc,
        ).replace(tzinfo=None)
        with db().connect() as c:
            revoked = c.execute(
                select(revoked_access_tokens.c.token_hash).where(
                    revoked_access_tokens.c.token_hash == digest(token),
                    revoked_access_tokens.c.expires_at > now,
                ),
            ).first()
            if revoked:
                abort(401)
            g.user=identity(c,int(claims['sub']))
    except (ValueError,jwt.InvalidTokenError): abort(401)
    if not g.user:
        abort(401)
    if g.user['role'] not in {'admin','analyst','territory_manager','sales_rep'}:
        abort(403)
    if request.blueprint in {'advanced','datasets'} and g.user['role'] not in {'admin','analyst'}: abort(403)

