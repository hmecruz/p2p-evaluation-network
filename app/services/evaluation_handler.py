import uuid
import os
import zipfile
import tempfile
import subprocess
import requests
from config.config import Config
from config.logger import get_logger
import glob

logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.NODE_ROLE.lower() == "super_peer"


def submit_evaluation_handler_zip(file):
    if not is_super_node():
        logger.info("Forwarding ZIP evaluation request to SuperNode")
        return forward_to_super_node(file=file)

    evaluation_id = str(uuid.uuid4())

    if not file:
        raise ValueError("No file provided for evaluation")

    logger.info(f"SuperNode received ZIP for evaluation: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)

            try:
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    validate_zip_members(zip_ref)
                    zip_ref.extractall(temp_dir)
            except zipfile.BadZipFile as e:
                logger.error(f"Invalid ZIP file: {e}")
                raise ValueError("Uploaded file is not a valid ZIP archive")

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


def submit_evaluation_handler_modules(file, evaluation_id, modules):
    """
    Handle the multipart/form-data submission to /evaluation/modules:
    - file: ZIP containing exactly one project
    - evaluation_id: existing evaluation ID
    - modules: list of test module filenames
    """
    if not is_super_node():
        logger.info("Forwarding module-based evaluation request to SuperNode")
        return forward_to_super_node(
            file=file,
            evaluation_id=evaluation_id,
            modules=modules,
            modules_mode=True
        )

    if not file or not evaluation_id or not isinstance(modules, list):
        raise ValueError("file, evaluation_id, and modules (list) are required")

    logger.info(f"SuperNode handling module‐specific evaluation: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            # Save and extract zip
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                validate_zip_members(zip_ref)
                zip_ref.extractall(temp_dir)

            # Expect exactly one project folder
            subdirs = [
                d for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d))
            ]
            if len(subdirs) != 1:
                raise ValueError("ZIP must contain exactly one project folder")
            project_dir = os.path.join(temp_dir, subdirs[0])

            # Verify modules exist under tests/
            tests_dir = os.path.join(project_dir, "tests")
            missing = [
                m for m in modules
                if not os.path.exists(os.path.join(tests_dir, m))
            ]
            if missing:
                raise ValueError(f"Modules not found in tests/: {missing}")

            # Distribute only these modules
            distribute_projects_to_peers(project_dir, evaluation_id, modules)

        # Return the same evaluation_id and echo modules
        return evaluation_id, modules

    except Exception as e:
        logger.exception("Failed to process module‐specific evaluation request")
        raise


# --- Helpers ---

def forward_to_super_node(**kwargs):
    super_ip = Config.SUPER_PEER_HOST
    super_port = Config.SUPER_PEER_PORT
    url = f"http://{super_ip}:{super_port}/evaluation"
    if kwargs.pop("modules_mode", False):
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

    tokenized_url = repo_url.replace("https://", f"https://{token}@") if token else repo_url

    try:
        subprocess.run(
            ["git", "clone", tokenized_url, destination],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60
        )
        logger.info(f"Cloned {repo_url} to {destination}")
    except subprocess.CalledProcessError as e:
        logger.error(f"Git clone failed for {repo_url}: {e.stderr.decode().strip()}")
        raise


def validate_zip_members(zip_ref: zipfile.ZipFile):
    for member in zip_ref.namelist():
        if ".." in member or member.startswith("/"):
            raise ValueError("ZIP file contains unsafe paths")


def distribute_projects_to_peers(project_path: str, evaluation_id: str, modules: list = None, lb=None, log_prefix=None):
    logger.info(f"{log_prefix() if log_prefix else ''}Distributing the project under evaluation ID {evaluation_id}")

    try:
        assignments = []
        tests_path = os.path.join(project_path, "tests")
        if not os.path.isdir(tests_path):
            logger.warning(f"{log_prefix() if log_prefix else ''} No 'tests' directory in {project_path}")
            raise FileNotFoundError(f"No 'tests' directory found in {project_path}")
        
        test_modules = glob.glob(os.path.join(tests_path, "*.py"))
        if not test_modules:
            logger.warning(f"{log_prefix() if log_prefix else ''} No test modules found in {tests_path}")
            raise FileNotFoundError(f"No test modules found in {tests_path}")

        for test_module in test_modules:
            peer = lb.select_server() if lb else None
            if not peer:
                logger.error(f"{log_prefix() if log_prefix else ''} No available peers to assign {test_module}")
                continue

            logger.info(f"{log_prefix() if log_prefix else ''} Assigning {test_module} to peer {peer}")
            assignments.append({
                "test_module": test_module,
                "peer": peer
            })

        send_to_peers(project_path, assignments, evaluation_id, log_prefix)
    except FileNotFoundError as e:
        logger.error(f"{log_prefix() if log_prefix else ''} Error in distribute_projects_to_peers: {e}")


def send_to_peers(project_path: str, assignments: list, evaluation_id: str, log_prefix=None):
    logger.info(f"{log_prefix() if log_prefix else ''} Sending assignments to peers for evaluation ID {evaluation_id}")

    peer_modules = {}
    for assignment in assignments:
        peer = assignment["peer"]
        test_module = assignment["test_module"]
        if peer not in peer_modules:
            peer_modules[peer] = []
        peer_modules[peer].append(test_module)

    for peer, modules in peer_modules.items():
        peer_ip, peer_port = peer
        url = f"http://{peer_ip}:{peer_port}/evaluation/modules"
        payload = {
            "projects": [project_path],
            "modules": modules
        }

        try:
            response = requests.post(url, json=payload)
            if response.status_code == 200:
                logger.info(f"{log_prefix() if log_prefix else ''} Successfully sent modules to {peer}")
            else:
                logger.error(f"{log_prefix() if log_prefix else ''} Failed to send modules to {peer}: {response.status_code} - {response.text}")
        except requests.RequestException as e:
            logger.error(f"{log_prefix() if log_prefix else ''} Error sending modules to {peer}: {e}")


def list_evaluations():
    pass


def get_evaluation(evaluation_id):
    pass
