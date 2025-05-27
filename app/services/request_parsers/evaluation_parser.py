from flask import request
from werkzeug.datastructures import FileStorage
from flask import jsonify

from config.logger import get_logger

logger = get_logger(__name__)

def parse_json_submission():
    data = request.get_json() or {}
    auth_token = data.get('auth_token')
    projects = data.get('projects')
    
    if not auth_token or not isinstance(projects, list):
        raise ValueError("auth_token and projects (array) are required")
    
    return auth_token, projects

def parse_multipart_submission():
    file: FileStorage = request.files.get('file')
    if not file:
        raise ValueError("Missing file in multipart/form-data")
    return file

def parse_module_submission():
    file = request.files.get('file')
    evaluation_id = request.form.get('evaluation_id')
    modules = request.form.getlist('modules')
    
    if not file or not evaluation_id or not modules:
        raise ValueError("file, evaluation_id, and at least one modules[] field are required")
    
    return file, evaluation_id, modules

def parse_forwarded_response(response, key=None, context="", is_list=False):
    if response.status_code == 200:
        try:
            data = response.json()
            if is_list:
                return jsonify(data), 200
            if key:
                return jsonify({key: data.get(key)}), 200
            return jsonify(data), 200
        except Exception as e:
            logger.error(f"Invalid JSON in SuperNode response for {context}: {e}")
            return jsonify({'error': f'Invalid response from SuperNode ({context})'}), 502
    elif response.status_code == 404:
        return jsonify({'error': f'{context.title()} not found'}), 404
    else:
        logger.error(f"SuperNode returned error for {context}: {response.status_code} - {response.text}")
        return jsonify({'error': f'Failed to {context} from SuperNode'}), response.status_code
