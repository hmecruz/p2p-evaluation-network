from dotenv import load_dotenv
load_dotenv()   # Must run before Config is imported

from flask import Flask
from config.config import Config

from .services.bootstrap import init_p2p

from .endpoints.evaluation.routes import evaluation_bp
from .endpoints.network.routes import network_bp
from .endpoints.statistics.routes import statistics_bp

def create_app():
    app = Flask(__name__)

    # Load configuration from environment variables into Flask config
    app.config.from_object(Config)

    # Register all your Blueprints
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(network_bp)
    app.register_blueprint(statistics_bp)

    init_p2p(app)

    return app
