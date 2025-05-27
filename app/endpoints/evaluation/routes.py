from flask import Blueprint, request, Response, jsonify
from .handlers import (
    submit_evaluation_handler_zip,
    submit_evaluation_handler_token,
    submit_evaluation_handler_modules,
    list_evaluations_handler,
    get_evaluation_handler,
)
from ...services.request_parsers.evaluation_parser import (
    parse_json_submission,
    parse_multipart_submission,
    parse_module_submission,
)
from ...utils.response_utils import (
    standard_response, 
    handle_value_error, 
    handle_server_error,
)
from config.logger import get_logger
from ...services.request_parsers.evaluation_parser import (
    parse_json_submission,
    parse_multipart_submission,
    parse_module_submission
)

logger = get_logger(__name__)
evaluation_bp = Blueprint('evaluation', __name__)

# === Route Handlers ===

def submit_evaluation():
    logger.info("Received request to submit evaluation.")
    content_type = request.content_type or ""

    try:
        if 'multipart/form-data' in content_type:
            file = parse_multipart_submission()
            evaluation_id = submit_evaluation_handler_zip(file=file)

        elif 'application/json' in content_type:
            auth_token, projects = parse_json_submission()
            evaluation_id = submit_evaluation_handler_token(auth_token, projects)

        else:
            logger.error("Invalid content type")
            return jsonify({'error': 'Invalid content type'}), 400

        logger.debug(f"evaluation_id type: {type(evaluation_id)}; value: {evaluation_id}")

        return standard_response({'evaluation_id': evaluation_id})

    except ValueError as ve:
        return handle_value_error(ve)
    except Exception as e:
        return handle_server_error(e, logger, context="submit_evaluation")


def submit_evaluation_with_modules():
    try:
        file, evaluation_id, modules = parse_module_submission()
        submitted_id, modules_submitted = submit_evaluation_handler_modules(
            file=file, evaluation_id=evaluation_id, modules=modules
        )
        return standard_response({
            'evaluation_id': submitted_id,
            'modules_submitted': modules_submitted
        })

    except ValueError as ve:
        return handle_value_error(ve)
    except Exception as e:
        return handle_server_error(e, logger, context="submit_evaluation_with_modules")


def list_evaluations():
    try:
        evaluations = list_evaluations_handler() or []

        return standard_response([
            {'evaluation_id': eval_id} for eval_id in evaluations
        ])
    except Exception as e:
        return handle_server_error(e, logger, context="list_evaluations")


def get_evaluation(id):
    try:
        evaluation = get_evaluation_handler(id)

        if not evaluation:
            return jsonify({'error': 'Evaluation not found'}), 404

        return standard_response(evaluation)
    except Exception as e:
        return handle_server_error(e, logger, context="get_evaluation")


# === Register Routes ===

evaluation_bp.add_url_rule('/evaluation', view_func=submit_evaluation, methods=['POST'])
evaluation_bp.add_url_rule('/evaluation/modules', view_func=submit_evaluation_with_modules, methods=['POST'])
evaluation_bp.add_url_rule('/evaluation', view_func=list_evaluations, methods=['GET'])
evaluation_bp.add_url_rule('/evaluation/<id>', view_func=get_evaluation, methods=['GET'])
