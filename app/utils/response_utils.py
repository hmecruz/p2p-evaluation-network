from flask import jsonify, Response

def standard_response(result, success_status=200, error_status=400):
    if isinstance(result, Response):
        return result, result.status_code
    if isinstance(result, dict):
        return jsonify(result), success_status
    return jsonify({'error': 'Unexpected result format'}), error_status

def handle_value_error(ve):
    return jsonify({'error': str(ve)}), 400

def handle_server_error(e, logger, context=""):
    logger.exception(f"{context} - {str(e)}")
    return jsonify({'error': 'Internal server error'}), 500