import os, hashlib, secrets
from datetime import datetime, timedelta, timezone
import jwt
from flask import Blueprint, request, g, jsonify, abort, current_app
from sqlalchemy import select, insert, update
from werkzeug.security import check_password_hash
from platform_core.database import users, roles, refresh_tokens
bp=Blueprint('auth',__name__,url_prefix='/api/v1/auth')
def db(): return current_app.extensions['database']
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def identity(c,uid):
    return c.execute(select(users.c.id,users.c.email,roles.c.name.label('role')).join(roles,users.c.role_id==roles.c.id).where(users.c.id==uid)).mappings().first()
def issue(c,uid):
    now=datetime.now(timezone.utc); token=secrets.token_urlsafe(48)
    c.execute(insert(refresh_tokens).values(user_id=uid,token_hash=digest(token),expires_at=(now+timedelta(days=7)).replace(tzinfo=None)))
    return dict(access_token=jwt.encode({'sub':str(uid),'exp':now+timedelta(minutes=15),'iat':now,'type':'access'},current_app.config['JWT_SECRET'],algorithm='HS256'),refresh_token=token)
@bp.post('/login')
def login():
    p=request.get_json();
    with db().begin() as c:
        u=c.execute(select(users).where(users.c.email==p.get('email'))).mappings().first()
        if not u or not check_password_hash(u['password_hash'],p.get('password','')): abort(401)
        return jsonify(data=issue(c,u['id']))
@bp.post('/refresh')
def refresh():
    with db().begin() as c:
        r=c.execute(select(refresh_tokens).where(refresh_tokens.c.token_hash==digest(request.get_json().get('refresh_token',''))).with_for_update()).mappings().first()
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        if not r or r['revoked_at'] or r['expires_at']<=now: abort(401)
        c.execute(update(refresh_tokens).where(refresh_tokens.c.id==r['id']).values(revoked_at=now))
        return jsonify(data=issue(c,r['user_id']))
@bp.post('/logout')
def logout():
    with db().begin() as c:
        c.execute(update(refresh_tokens).where(refresh_tokens.c.user_id==g.user['id'],refresh_tokens.c.token_hash==digest(request.get_json().get('refresh_token',''))).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None)))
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
        with db().connect() as c: g.user=identity(c,int(claims['sub']))
    except (ValueError,jwt.InvalidTokenError): abort(401)
    if not g.user or g.user['role'] not in {'admin','analyst','territory_manager','sales_rep'}: abort(403)
    if request.blueprint in {'advanced','datasets'} and g.user['role'] not in {'admin','analyst'}: abort(403)

