import uuid
import os
import zipfile
import tempfile
import requests
from config.config import Config
from config.logger import get_logger

logger = get_logger(__name__)

def is_super_node() -> bool:
    return Config.NODE_ROLE.lower() == "super_peer"

def submit_evaluation_handler(file=None, auth_token=None, projects=None):
    """Handle evaluation submission depending on node role."""

    if not is_super_node():
        logger.info("Forwarding evaluation request to SuperNode")
        return forward_to_super_node(file=file, auth_token=auth_token, projects=projects)

    evaluation_id = str(uuid.uuid4())

    if file:
        logger.info(f"SuperNode received ZIP for evaluation: {evaluation_id}")
        temp_dir = tempfile.mkdtemp()
        zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
        file.save(zip_path)
        
        # Extract projects
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)

        # Each subdirectory = one project
        project_dirs = [os.path.join(temp_dir, d) for d in os.listdir(temp_dir) if os.path.isdir(os.path.join(temp_dir, d))]
        
        logger.info(f"Extracted {len(project_dirs)} projects for evaluation")
        
        # Here: Delegate each project to peers via load balancer (you must implement this logic)
        distribute_projects_to_peers(project_dirs, evaluation_id)
        
        return evaluation_id

    elif auth_token and projects:
        logger.info(f"SuperNode received GitHub project list for evaluation: {evaluation_id}")
        # Clone each repo and then distribute similarly (placeholder)
        # Optionally use GitPython or subprocess to run `git clone`
        # Then delegate to peers
        return evaluation_id

    else:
        raise ValueError("Invalid evaluation submission input")

def submit_evaluation_with_modules_handler(auth_token, projects, modules):
    """Handle evaluation of a specific project and test modules."""
    evaluation_id = str(uuid.uuid4())

    if not is_super_node():
        logger.info("Forwarding evaluation with modules to SuperNode")
        return forward_to_super_node(auth_token=auth_token, projects=projects, modules=modules, modules_mode=True)

    if not projects or len(projects) != 1:
        raise ValueError("Only one project must be provided for module-based evaluation.")

    project_url = projects[0]
    logger.info(f"SuperNode received module-based evaluation request for {project_url}")
    
    # Example: Clone the project, extract the path to the pytest modules, and pass to a specific node
    # This assumes `modules` is a list of pytest module names (strings)
    # Implement proper delegation based on module names
    delegate_module_test(project_url, modules, evaluation_id)

    return evaluation_id

# --- Helper functions ---

def forward_to_super_node(**kwargs):
    """Forward the request to the SuperNode."""
    super_ip = Config.SUPER_PEER_IP
    super_port = Config.SUPER_PEER_PORT
    url = f"http://{super_ip}:{super_port}/evaluation"
    
    modules_mode = kwargs.pop("modules_mode", False)
    if modules_mode:
        url += "/modules"

    if "file" in kwargs and kwargs["file"]:
        files = {'file': kwargs["file"]}
        response = requests.post(url, files=files)
    else:
        payload = {k: v for k, v in kwargs.items() if v is not None}
        headers = {'Content-Type': 'application/json'}
        response = requests.post(url, json=payload, headers=headers)

    if response.status_code == 200:
        return response.json()['evaluation_id']
    else:
        raise Exception(f"Failed to submit evaluation to SuperNode: {response.text}")

def distribute_projects_to_peers(project_dirs, evaluation_id):
    """Simulate load balancing of projects to peer nodes."""
    logger.info(f"Distributing {len(project_dirs)} projects under evaluation ID {evaluation_id}")
    # TODO: Implement distribution logic to nodes (e.g., round-robin or usage-based)
    pass

def delegate_module_test(project_url, modules, evaluation_id):
    """Simulate delegation of module-specific testing."""
    logger.info(f"Delegating module tests: {modules} for {project_url}")
    # TODO: Clone project, identify test modules, and assign them
    pass
