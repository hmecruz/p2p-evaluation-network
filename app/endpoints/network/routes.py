from flask import Blueprint, jsonify
from .handlers import get_network_connections

from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)

# Create the Blueprint
network_bp = Blueprint('network', __name__)

class NetworkRoutes:
    def __init__(self, blueprint: Blueprint):
        self.bp = blueprint
        self.bp.add_url_rule('/network', view_func=self.get_network, methods=['GET'])

    def get_network(self):
        """Get the list of P2P network node connections."""
        connections = get_network_connections()
        if connections:
            return jsonify(connections), 200
        return jsonify({'error': 'No connections found'}), 404


# Initialize the routes
NetworkRoutes(network_bp)
