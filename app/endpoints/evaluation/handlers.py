import uuid
import os
import zipfile
import tempfile
import subprocess
import requests
from config.config import Config
from config.logger import get_logger

logger = get_logger(__name__)

def is_super_node() -> bool:
    return Config.NODE_ROLE.lower() == "super_peer"

def submit_evaluation_handler_zip(file):
    """Handle ZIP-based evaluation submission."""
    if not is_super_node():
        logger.info("Forwarding ZIP evaluation request to SuperNode")
        return forward_to_super_node(file=file)

    evaluation_id = str(uuid.uuid4())

    if not file or not file.filename:
        raise ValueError("No file provided for evaluation")

    logger.info(f"SuperNode received ZIP for evaluation: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)

            try:
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(temp_dir)
            except zipfile.BadZipFile as e:
                logger.error(f"Invalid ZIP file: {e}")
                raise ValueError("Uploaded file is not a valid ZIP archive")

            # Each subdirectory = one project
            project_dirs = [
                os.path.join(temp_dir, d)
                for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d))
            ]

            logger.info(f"Extracted {len(project_dirs)} projects for evaluation")

            for project_dir in project_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id)

            return evaluation_id
    except Exception as e:
        logger.exception("Failed to process ZIP evaluation request")
        raise

def submit_evaluation_handler_token(auth_token, projects):
    """Handle GitHub-based evaluation submission."""
    if not is_super_node():
        logger.info("Forwarding GitHub evaluation request to SuperNode")
        return forward_to_super_node(auth_token=auth_token, projects=projects)

    evaluation_id = str(uuid.uuid4())

    if not auth_token or not projects:
        raise ValueError("Both auth_token and projects list must be provided")

    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise ValueError("Projects must be a list of GitHub URLs")

    logger.info(f"SuperNode received GitHub project list for evaluation: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            cloned_dirs = []

            for i, repo_url in enumerate(projects):
                clone_path = os.path.join(temp_dir, f"repo_{i}")
                try:
                    clone_repo_with_token(repo_url, auth_token, clone_path)
                    cloned_dirs.append(clone_path)
                except Exception as e:
                    logger.error(f"Skipping failed repo: {repo_url} - {e}")

            logger.info(f"Successfully cloned {len(cloned_dirs)} of {len(projects)} projects")

            for project_dir in cloned_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id)

            return evaluation_id
    except Exception as e:
        logger.exception("Failed to process GitHub evaluation request")
        raise

# --- Helper functions ---

def forward_to_super_node(**kwargs):
    """Forward the request to the SuperNode."""
    super_ip = Config.SUPER_PEER_IP
    super_port = Config.SUPER_PEER_PORT
    url = f"http://{super_ip}:{super_port}/evaluation"

    modules_mode = kwargs.pop("modules_mode", False)
    if modules_mode:
        url += "/modules"

    try:
        if "file" in kwargs and kwargs["file"]:
            files = {'file': kwargs["file"]}
            response = requests.post(url, files=files)
        else:
            payload = {k: v for k, v in kwargs.items() if v is not None}
            headers = {'Content-Type': 'application/json'}
            response = requests.post(url, json=payload, headers=headers)

        response.raise_for_status()
        return response.json()['evaluation_id']
    except requests.RequestException as e:
        logger.error(f"Failed to submit evaluation to SuperNode: {e}")
        raise

def clone_repo_with_token(repo_url: str, token: str, destination: str):
    if not repo_url.startswith("https://"):
        raise ValueError("Only HTTPS URLs are supported for GitHub cloning")

    tokenized_url = repo_url.replace("https://", f"https://{token}@")

    try:
        subprocess.run(
            ["git", "clone", tokenized_url, destination],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        logger.info(f"Cloned {repo_url} to {destination}")
    except subprocess.CalledProcessError as e:
        logger.error(f"Git clone failed for {repo_url}: {e.stderr.decode().strip()}")
        raise
