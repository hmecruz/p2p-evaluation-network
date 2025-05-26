from flask import request, jsonify
from werkzeug.datastructures import FileStorage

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
