from dotenv import load_dotenv
load_dotenv()   # Must run before Config is imported

import sys

from flask import Flask
from config.config import Config
from config.logger import get_logger
from config.logger_middleware import logging_context_middleware
from .bootstrap import init_p2p

from .endpoints.evaluation.routes import evaluation_bp
from .endpoints.network.routes import network_bp
from .endpoints.statistics.routes import statistics_bp

logger = get_logger(__name__)

def create_app():
    app = Flask(__name__)

    # Load and validate configuration from environment variables into Flask config
    app.config.from_object(Config)
    Config.validate_all()

    # Set up logging middleware 
    logging_context_middleware(app)

    # Register all your Blueprints
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(network_bp)
    app.register_blueprint(statistics_bp)

    try:
        init_p2p(app)
    except OSError as e:
        logger.error(f"Critical error during P2P initialization: {e}")
        sys.exit(1)

    return app
