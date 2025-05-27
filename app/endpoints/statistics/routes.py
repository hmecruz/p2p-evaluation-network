from flask import Blueprint, jsonify
from .handlers import get_statistics

from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)

# Create the Blueprint
statistics_bp = Blueprint('statistics', __name__)

class StatisticsRoutes:
    def __init__(self, blueprint: Blueprint):
        self.bp = blueprint
        self.bp.add_url_rule('/stats', view_func=self.get_stats, methods=['GET'])

    def get_stats(self):
        """Get aggregated and per-node statistics for evaluations."""
        stats = get_statistics()
        if stats:
            return jsonify(stats), 200
        return jsonify({'error': 'No statistics available'}), 404


# Initialize the routes
StatisticsRoutes(statistics_bp)
