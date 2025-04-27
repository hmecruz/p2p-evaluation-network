from dotenv import load_dotenv
load_dotenv()

from .endpoints.evaluation.routes import evaluation_bp
from .endpoints.network.routes import network_bp
from .endpoints.statistics.routes import statistics_bp

from flask import Flask

def create_app():
    app = Flask(__name__)

    # Load configuration from environment variables
    app.config.from_object('config.config.Config') 
    
    # Register the Blueprints
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(network_bp)
    app.register_blueprint(statistics_bp)

    return app
