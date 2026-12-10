from flask import Flask, jsonify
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
    app.before_request(protect)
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
