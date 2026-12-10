from flask import Flask, jsonify, request, g, abort
from sqlalchemy import text
from routes.integrations import bp as integration_bp
import uuid
from config import Config
from routes.dataset_routes import bp as dataset_bp
import os
from platform_core.database import engine
from platform_core.security import bp as auth_bp, protect
from routes.business import bp as business_bp
from routes.intelligence import bp as intelligence_bp
from routes.reports import bp as reports_bp
from routes.admin import bp as admin_bp
from routes.advanced_routes import bp as advanced_bp

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    secret=os.environ.get("JWT_SECRET", "")
    if len(secret)<32: raise RuntimeError("JWT_SECRET must contain at least 32 characters")
    app.config.update(JWT_SECRET=secret, MAX_CONTENT_LENGTH=16*1024*1024)
    app.extensions["database"]=engine()
    @app.before_request
    def request_context():
        g.request_id=str(uuid.uuid4())
        if request.method=='OPTIONS': return '',204
        if request.endpoint=='auth.login':
            import redis
            r=redis.Redis.from_url(os.environ.get('REDIS_URL','redis://redis:6379/0'))
            key='login:'+str(request.remote_addr)
            with r.pipeline(transaction=True) as pipe:
                count,_=pipe.incr(key).expire(key,60,nx=True).execute()
            if count>10: abort(429)
    app.before_request(protect)
    @app.after_request
    def headers(response):
        response.headers['X-Request-ID']=g.get('request_id','')
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Cache-Control']='no-store'
        origin=request.headers.get('Origin')
        if origin and origin in os.environ.get('CORS_ORIGINS','').split(','):
            response.headers['Access-Control-Allow-Origin']=origin
            response.headers['Access-Control-Allow-Headers']='Authorization, Content-Type'
            response.headers['Access-Control-Allow-Methods']='GET, POST, PATCH, DELETE, OPTIONS'
            response.headers['Vary']='Origin'
        return response
    app.register_blueprint(integration_bp)
    @app.get('/api/v1/ready')
    def ready():
        try:
            import redis
            with app.extensions['database'].connect() as c: c.execute(text('SELECT 1'))
            redis.Redis.from_url(os.environ.get('REDIS_URL','redis://redis:6379/0')).ping()
            return jsonify(data={'ready':True})
        except Exception: return jsonify(data={'ready':False}),503
    @app.get('/api/v1/health')
    def api_health(): return jsonify(data={'healthy':True})
    app.register_blueprint(intelligence_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(business_bp)
    app.register_blueprint(advanced_bp)
    app.register_blueprint(dataset_bp)
    @app.get('/health')
    def health():
        return jsonify(status='healthy', service='Prediction Engine')
    @app.errorhandler(500)
    def internal_error(error):
        return jsonify(error='Internal server error'), 500
    return app

app = create_app()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
