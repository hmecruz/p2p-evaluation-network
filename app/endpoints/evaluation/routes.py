from flask import Blueprint, request, jsonify
from .handlers import (
    submit_evaluation_handler_zip,
    submit_evaluation_handler_token,
    submit_evaluation_handler_modules,
    list_evaluations,
    get_evaluation
)
from config.logger import get_logger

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
        """Submit a new evaluation (via ZIP file or GitHub links)."""
        logger.info("Received request to submit evaluation.")
        content_type = request.content_type or ""
        if 'multipart/form-data' in content_type:
            file = request.files.get('file')
            if file is None:
                logger.error("Missing file in multipart/form-data")
                return jsonify({'error': 'Missing file in multipart/form-data'}), 400
            evaluation_id = submit_evaluation_handler_zip(file=file)

        elif 'application/json' in content_type:
            data = request.get_json() or {}
            auth_token = data.get('auth_token')
            projects = data.get('projects')
            if not auth_token or not isinstance(projects, list):
                logger.error("Invalid JSON payload: auth_token and projects (array) are required")
                return jsonify({'error': 'auth_token and projects (array) are required'}), 400
            evaluation_id = submit_evaluation_handler_token(auth_token=auth_token, projects=projects)

        else:
            logger.error("Submit Evaluation - Invalid content type")
            return jsonify({'error': 'Invalid content type'}), 400

        return jsonify({'evaluation_id': evaluation_id}), 200

    def submit_evaluation_with_modules(self):
        """
        Submit a ZIP (one project) plus existing evaluation_id and list of modules.
        Matches POST /evaluation/modules spec.
        """
        content_type = request.content_type or ""
        if 'multipart/form-data' not in content_type:
            return jsonify({'error': 'Content-Type must be multipart/form-data'}), 400

        file = request.files.get('file')
        evaluation_id = request.form.get('evaluation_id')
        # modules[] form fields
        modules = request.form.getlist('modules')

        # Validate presence
        if not file or not evaluation_id or not modules:
            return jsonify({
                'error': 'file, evaluation_id, and at least one modules[] field are required'
            }), 400

        try:
            # Call into your service
            submitted_id, modules_submitted = submit_evaluation_handler_modules(
                file=file,
                evaluation_id=evaluation_id,
                modules=modules
            )
            # Return spec‐compatible JSON
            return jsonify({
                'evaluation_id': submitted_id,
                'modules_submitted': modules_submitted
            }), 200

        except ValueError as e:
            logger.error(f"Validation error: {e}")
            return jsonify({'error': str(e)}), 400

        except Exception as e:
            logger.exception("Error while submitting evaluation with modules.")
            return jsonify({'error': 'Internal server error'}), 500

    def list_evaluations(self):
        """List all submitted evaluations."""
        evaluations = list_evaluations() or []
        return jsonify([{'evaluation_id': eval_id} for eval_id in evaluations]), 200

    def get_evaluation(self, id):
        """Get the status and results of a specific evaluation."""
        evaluation = get_evaluation(id)
        if evaluation is not None:
            return jsonify(evaluation), 200
        else:
            return jsonify({'error': 'Evaluation not found'}), 404

# Initialize the routes
EvaluationRoutes(evaluation_bp)
