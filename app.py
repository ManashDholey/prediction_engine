from flask import Flask, jsonify
from config import Config
from routes.dataset_routes import bp as dataset_bp
from routes.prediction_routes import prediction_bp
from routes.advanced_routes import bp as advanced_bp

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.register_blueprint(prediction_bp)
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
