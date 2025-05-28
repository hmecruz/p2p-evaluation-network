from flask import Blueprint, jsonify
from .handlers import get_statistics

from config.logger import get_logger


from ...utils.response_utils import (
    standard_response, 
    handle_server_error,
)

# Logging setup
logger = get_logger(__name__)

# Create the Blueprint
statistics_bp = Blueprint('statistics', __name__)


def get_stats(self):
    """Get the statistics of the SuperNode."""
    try:
        stats = get_statistics()
        if not stats:
            logger.warning("No statistics available.")
            return jsonify({'error': 'No statistics available'}), 404
        return standard_response(stats)

    except Exception as e:
        return handle_server_error(e, logger, context="get_stats")


# Initialize the routes
statistics_bp.add_url_rule('/stats', view_func=get_stats, methods=['GET'])
