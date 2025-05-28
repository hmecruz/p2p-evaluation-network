from flask import Blueprint, jsonify
from .handlers import get_network_connections

from ...utils.response_utils import (
    standard_response, 
    handle_server_error,
)

from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)

# Create the Blueprint
network_bp = Blueprint('network', __name__)


# === Route Handlers ===

def get_network():
    """Get the network connections of the SuperNode."""
    try:
        connections = get_network_connections()
        if not connections:
            logger.warning("No network connections found.")
            return jsonify({'error': 'No network connections available'}), 404
        return standard_response(connections)

    except Exception as e:
        return handle_server_error(e, logger, context="get_network")


network_bp.add_url_rule('/network', view_func=get_network, methods=['GET'])
