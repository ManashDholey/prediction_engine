import zipfile

from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import insert, select

from platform_core.database import data_sources, ingestion_jobs
from platform_core.security import db
from services.connectors import (
    FileConnector,
    MockConnector,
    MySQLConnector,
    RESTConnector,
)
from services.ingestion import ingest
from utils.http import json_object

bp=Blueprint('integrations',__name__,url_prefix='/api/v1')
@bp.before_request
def admin_only():
    if g.user['role']!='admin': abort(403)
def source(name,kind):
    with db().begin() as c: return c.execute(insert(data_sources).values(name=name,kind=kind,config={})).inserted_primary_key[0]
def run(sid,adapter):
    with db().begin() as c: job=c.execute(insert(ingestion_jobs).values(source_id=sid,status='running')).inserted_primary_key[0]
    ingest(db(),job,adapter); return jsonify(data={'job_id':job}),201
@bp.post('/data-sources')
def create():
    p=json_object(); kind=p.get('kind'); name=p.get('name')
    if not isinstance(kind, str) or kind not in {'mysql','rest','crm','erp'} or not isinstance(name,str) or not 0<len(name)<=255: abort(400)
    return jsonify(data={'id':source(name,kind)}),201
@bp.post('/ingestion/upload')
def upload():
    import uuid
    f=request.files.get('file'); kind=f.filename.rsplit('.',1)[-1].lower() if f and f.filename else ''
    if kind not in {'csv','xlsx'}: abort(400)
    if kind == 'xlsx':
        if not zipfile.is_zipfile(f.stream):
            abort(400, description='Uploaded XLSX is not a valid Excel file')
        f.stream.seek(0)
    else:
        prefix = f.stream.read(4096)
        f.stream.seek(0)
        if b'\x00' in prefix or not prefix.strip():
            abort(400, description='Uploaded CSV is not valid text')
    try:
        return run(
            source('upload-'+str(uuid.uuid4()),kind),
            FileConnector(f.stream,kind),
        )
    except ValueError as error:
        abort(400, description=str(error))
@bp.post('/ingestion/<int:sid>/sync')
def sync(sid):
    with db().connect() as c: kind=c.execute(select(data_sources.c.kind).where(data_sources.c.id==sid)).scalar()
    adapter={'mysql':MySQLConnector,'rest':RESTConnector,'crm':MockConnector,'erp':MockConnector}.get(kind)
    if not adapter: abort(404)
    return run(sid,adapter())
@bp.get('/ingestion/jobs/<int:id>')
def job(id):
    with db().connect() as c: row=c.execute(select(ingestion_jobs).where(ingestion_jobs.c.id==id)).mappings().first()
    if not row: abort(404)
    return jsonify(data=dict(row))
