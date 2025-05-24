import uuid
import os
import zipfile
import tempfile
import subprocess
import requests
from config.config import Config
from config.logger import get_logger
import glob
from flask import current_app
import json

logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def submit_evaluation_handler_zip(file):
    logger.info("Received ZIP evaluation submission.")

    if not is_super_node():
        super_ip = current_app.config['SUPER_PEER_HOST']
        super_port = current_app.config['SUPER_PEER_PORT']
        peer_ip = current_app.config['PEER_HOST']
        peer_port = current_app.config['PEER_PORT']
        logger.info(f"Node {peer_ip}:{peer_port} is not SuperNode. Forwarding ZIP to SuperNode at {super_ip}:{super_port}")
        return forward_to_super_node(file=file)
    
    super_node = getattr(current_app, 'super_node', None)
    if not super_node:
        logger.error("SuperNode not initialized. Cannot forward ZIP file.")
        raise RuntimeError("SuperNode not initialized")

    evaluation_id = str(uuid.uuid4())
    if not file:
        raise ValueError("No ZIP file was provided in the request")

    logger.info(f"SuperNode {current_app.config['PEER_HOST']}:{current_app.config['PEER_PORT']} handling evaluation ID: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)

            try:
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    validate_zip_members(zip_ref)
                    zip_ref.extractall(temp_dir)
                    logger.info(f"ZIP file extracted to temporary directory: {temp_dir}")
            except zipfile.BadZipFile as e:
                logger.error(f"Invalid ZIP archive: {e}")
                raise ValueError("Uploaded file is not a valid ZIP archive")

            # Get directories that are projects
            project_dirs = [
                os.path.join(temp_dir, d)
                for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d))
            ]

            if not project_dirs:
                logger.warning("No valid project directories found in the ZIP")
                raise ValueError("No project directories found in the ZIP file")

            logger.info(f"Found {len(project_dirs)} projects to evaluate.")

            for project_dir in project_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id, super_node.load_balancer)

            return evaluation_id
    except Exception as e:
        logger.exception(f"Unhandled error during ZIP evaluation processing: {e}")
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
    
    if not file or not evaluation_id or not isinstance(modules, list):
        raise ValueError("file, evaluation_id, and modules (list) are required")

    logger.info(f"Node handling module specific evaluation: {evaluation_id}")

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            # Save and extract zip
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                validate_zip_members(zip_ref)
                zip_ref.extractall(temp_dir)

            subdirs = [
                d for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d))
            ]
            project_dir = os.path.join(temp_dir, subdirs[0])

            # Verify modules exist under tests/
            tests_dir = os.path.join(project_dir, "tests")
            missing = [
                m for m in modules
                if not os.path.exists(os.path.join(tests_dir, m))
            ]
            if missing:
                raise ValueError(f"Modules not found in tests/: {missing}")

            # Execute the project
            # TODO - Run the specified pytest modules
            # Execute the specified test modules with pytest and pytest-reportlog
            logger.info(f"Executing modules: {modules} in {project_dir}")

            reportlog_path = os.path.join(project_dir, "reportlog.json")
            module_paths = [os.path.join("tests", m) for m in modules]
            try:
                completed = subprocess.run(
                    [
                        "pytest",
                        *module_paths,
                        "--maxfail=1",
                        "--disable-warnings",
                        "-q",
                        f"--report-log={reportlog_path}"
                    ],
                    cwd=project_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=120
                )
                logger.info(f"Pytest return code: {completed.returncode}")
                logger.debug(f"Pytest stdout: {completed.stdout.decode()}")
                logger.debug(f"Pytest stderr: {completed.stderr.decode()}")
                results = []
                if os.path.exists(reportlog_path):
                    with open(reportlog_path, "r") as repf:
                        for line in repf:
                            try:
                                results.append(json.loads(line))
                            except Exception:
                                continue
                else:
                    results = None

            except Exception as e:
                logger.error(f"Error running pytest: {e}")
                results = {"error": str(e)}

            logger.info(f"Pytest results: {results}")

            storage = getattr(current_app, "node_storage", None)
            if storage:
                storage.add_evaluation(evaluation_id, results)

        # Return the evaluation_id, modules, and results
        return evaluation_id, modules


    except Exception as e:
        logger.exception("Failed to process module specific evaluation request")
        raise


# --- Helpers ---

def forward_to_super_node(**kwargs):
    super_ip = Config.SUPER_PEER_HOST
    super_port = Config.SUPER_PEER_PORT
    url = f"http://{super_ip}:{super_port}/evaluation"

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


def distribute_projects_to_peers(project_path: str, evaluation_id: str, load_balancer):
    peer_host = current_app.config['PEER_HOST']
    peer_port = current_app.config['PEER_PORT']
    prefix = f"[SuperNode {peer_host}:{peer_port}]"

    logger.info(f"{prefix} Distributing evaluation ID {evaluation_id}")

    try:
        assignments = []
        tests_path = os.path.join(project_path, "tests")

        if not os.path.isdir(tests_path):
            msg = f"{prefix} No 'tests' directory found in project path: {project_path}"
            logger.warning(msg)
            raise FileNotFoundError(msg)

        test_modules = glob.glob(os.path.join(tests_path, "*.py"))
        if not test_modules:
            msg = f"{prefix} No test modules found in {tests_path}"
            logger.warning(msg)
            raise FileNotFoundError(msg)

        for test_module in test_modules:
            peer = load_balancer.select_server()
            if not peer:
                msg = f"{prefix} No available peers to assign test module: {test_module}"
                logger.error(msg)
                raise ValueError(msg)

            logger.info(f"{prefix} Assigning test module {os.path.basename(test_module)} to peer {peer}")
            assignments.append({
                "test_module": test_module,
                "peer": peer
            })

        send_work_to_peers(project_path, assignments, evaluation_id)
    except Exception as e:
        logger.exception(f"{prefix} Error in distribute_projects_to_peers: {e}")
        raise


def send_work_to_peers(project_path: str, assignments: list, evaluation_id: str):
    peer_host = current_app.config['PEER_HOST']
    peer_port = current_app.config['PEER_PORT']
    peer_flask_host = current_app.config['HOST']
    peer_flask_port = current_app.config['PORT']
    prefix = f"[SuperNode {peer_host}:{peer_port}]"

    logger.info(f"{prefix} Sending test module assignments for evaluation ID {evaluation_id}")

    peer_modules = {}
    for assignment in assignments:
        peer = assignment["peer"]
        peer_modules.setdefault(peer, []).append(assignment["test_module"])

    zip_path = zip_directory(project_path)

    for peer, modules in peer_modules.items():
        url = f"http://{peer_flask_host}:{peer_flask_port}/evaluation/modules"
        try:
            with open(zip_path, 'rb') as f:
                files = {'file': ('project.zip', f, 'application/zip')}
                data = {
                    'evaluation_id': evaluation_id,
                    'modules': modules  # will be sent as multiple modules[] fields
                }

                response = requests.post(url, files=files, data=data)

            if response.status_code == 200:
                logger.info(f"{prefix} Successfully dispatched {len(modules)} module(s) to peer {peer}")
            else:
                logger.error(f"{prefix} Failed to send modules to {peer}: {response.status_code} - {response.text}")

        except requests.RequestException as e:
            logger.error(f"{prefix} Error sending modules to {peer}: {e}")
        except Exception as e:
            logger.exception(f"{prefix} Unexpected error while sending modules to {peer}")

    # Optionally delete the temp zip file after use
    try:
        os.remove(zip_path)
    except Exception as cleanup_error:
        logger.warning(f"{prefix} Failed to delete temporary zip file: {cleanup_error}")


def zip_directory(source_dir):
    """Create a temporary zip file from a directory and return its path."""
    temp_zip = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    with zipfile.ZipFile(temp_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(source_dir):
            for file in files:
                abs_path = os.path.join(root, file)
                rel_path = os.path.relpath(abs_path, start=source_dir)
                zipf.write(abs_path, arcname=rel_path)
    temp_zip.close()
    return temp_zip.name

def list_evaluations():
    pass


def get_evaluation(evaluation_id):
    pass
