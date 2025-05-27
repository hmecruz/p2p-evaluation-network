from flask import Blueprint, request, Response, jsonify
from .handlers import (
    submit_evaluation_handler_zip,
    submit_evaluation_handler_token,
    submit_evaluation_handler_modules,
    list_evaluations,
    get_evaluation
)
from config.logger import get_logger
from ...services.request_parsers.evaluation_parser import (
    parse_json_submission,
    parse_multipart_submission,
    parse_module_submission
)

logger = get_logger(__name__)
evaluation_bp = Blueprint('evaluation', __name__)

class EvaluationRoutes:
    def __init__(self, blueprint: Blueprint):
        self.bp = blueprint
        self.bp.add_url_rule('/evaluation', view_func=self.submit_evaluation, methods=['POST'])
        self.bp.add_url_rule('/evaluation/modules', view_func=self.submit_evaluation_with_modules, methods=['POST'])
        self.bp.add_url_rule('/evaluation', view_func=self.list_evaluations, methods=['GET'])
        self.bp.add_url_rule('/evaluation/<id>', view_func=self.get_evaluation, methods=['GET'])

    def submit_evaluation(self):
        logger.info("Received request to submit evaluation.")
        content_type = request.content_type or ""

        try:
            if 'multipart/form-data' in content_type:
                file = parse_multipart_submission()
                response = submit_evaluation_handler_zip(file=file)

            elif 'application/json' in content_type:
                auth_token, projects = parse_json_submission()
                response = submit_evaluation_handler_token(auth_token, projects)

            else:
                logger.error("Invalid content type")
                return jsonify({'error': 'Invalid content type'}), 400

            if isinstance(response, Response):
                logger.info("Returning response from evaluation handler")
                return response

            logger.info(f"Evaluation submitted successfully with ID: {response}")
            return jsonify({'evaluation_id': response}), 200

        except ValueError as ve:
            logger.error(f"Validation error: {ve}")
            return jsonify({'error': str(ve)}), 400

        except Exception as e:
            logger.exception("Unhandled error during evaluation submission")
            return jsonify({'error': 'Internal server error'}), 500

    def submit_evaluation_with_modules(self):
        try:
            file, evaluation_id, modules = parse_module_submission()
            submitted_id, modules_submitted = submit_evaluation_handler_modules(
                file=file, evaluation_id=evaluation_id, modules=modules
            )
            return jsonify({
                'evaluation_id': submitted_id,
                'modules_submitted': modules_submitted
            }), 200

        except ValueError as ve:
            logger.error(f"Validation error: {ve}")
            return jsonify({'error': str(ve)}), 400

        except Exception as e:
            logger.exception("Error while submitting evaluation with modules.")
            return jsonify({'error': 'Internal server error'}), 500

    def list_evaluations(self):
        evaluations = list_evaluations() or []
        return jsonify([{'evaluation_id': eval_id} for eval_id in evaluations]), 200

    def get_evaluation(self, id):
        evaluation = get_evaluation(id)
        if evaluation:
            return jsonify(evaluation), 200
        return jsonify({'error': 'Evaluation not found'}), 404


# Initialize routes
EvaluationRoutes(evaluation_bp)
