from flask import Blueprint, request, jsonify
from .handlers import submit_evaluation_handler_zip, submit_evaluation_handler_token, list_evaluations, get_evaluation

from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)
\
# Create the Blueprint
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
        content_type = request.content_type
        if 'multipart/form-data' in content_type:
            # Handle file upload (ZIP)
            file = request.files['file']
            evaluation_id = submit_evaluation_handler_zip(file=file)
        elif 'application/json' in content_type:
            # Handle JSON (GitHub links)
            data = request.get_json()
            auth_token = data['auth_token']
            projects = data['projects']
            evaluation_id = submit_evaluation_handler_token(auth_token=auth_token, projects=projects)
        else:
            return jsonify({'error': 'Invalid content type'}), 400
        return jsonify({'evaluation_id': evaluation_id}), 200
    
    def submit_evaluation_with_modules(self):
        """Submit an evaluation with specific modules to test."""
        try:
            if request.content_type != 'application/json':
                return jsonify({'error': 'Content-Type must be application/json'}), 400

            data = request.get_json()
            auth_token = data['auth_token']
            projects = data['projects']
            modules = data.get('modules', [])

            if not isinstance(modules, list):
                return jsonify({'error': 'Modules should be a list'}), 400

            evaluation_id = submit_evaluation_handler(auth_token=auth_token, projects=projects, modules=modules)
            return jsonify({'evaluation_id': evaluation_id}), 200

        except KeyError as e:
            logger.error(f"Missing required field: {e}")
            return jsonify({'error': f'Missing field: {e}'}), 400

        except Exception as e:
            logger.exception("Error while submitting evaluation with modules.")
            return jsonify({'error': str(e)}), 500

    def list_evaluations(self):
        """List all submitted evaluations."""
        evaluations = list_evaluations()
        return jsonify([{'evaluation_id': eval_id} for eval_id in evaluations]), 200

    def get_evaluation(self, id):
        """Get the status and results of a specific evaluation."""
        evaluation = get_evaluation(id)
        if evaluation:
            return jsonify(evaluation), 200
        else:
            return jsonify({'error': 'Evaluation not found'}), 404


# Initialize the routes
EvaluationRoutes(evaluation_bp)
