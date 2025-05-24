import uuid
import os
import zipfile
import tempfile
import subprocess
import json
from config.config import Config
from config.logger import get_logger
from flask import current_app
from .evaluation_utils import (
    clone_repo_with_token,
    distribute_projects_to_peers,
    forward_to_super_node
)
from ...utils.utils import validate_zip_members

logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def submit_evaluation_handler_zip(file):
    logger.info("Received ZIP evaluation submission.")

    if not is_super_node():
        super_ip = current_app.config['SUPER_PEER_HOST']
        super_port = current_app.config['SUPER_PEER_PORT']
        logger.info(f"Node is not SuperNode. Forwarding ZIP to SuperNode at {super_ip}:{super_port}")
        return forward_to_super_node(file=file)
    
    # Arguments validation
    if not file:
        raise ValueError("No ZIP file was provided in the request")

    evaluation_id = str(uuid.uuid4())
    logger.info(f"SuperNode handling ZIP evaluation ID: {evaluation_id}")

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

            super_node = getattr(current_app, 'super_node', None)
            for project_dir in project_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id, super_node.load_balancer)

            return evaluation_id
    except Exception as e:
        logger.exception(f"Unhandled error during ZIP evaluation processing: {e}")
        raise


def submit_evaluation_handler_token(auth_token, projects):
    logger.info("Received GitHub evaluation submission with auth token.")

    if not is_super_node():
        super_ip = current_app.config['SUPER_PEER_HOST']
        super_port = current_app.config['SUPER_PEER_PORT']
        logger.info(f"Node is not SuperNode. Forwarding GitHub evaluation request to SuperNode at {super_ip}:{super_port}")
        return forward_to_super_node(auth_token=auth_token, projects=projects)

    # Arguments validation
    if not auth_token or not projects:
        raise ValueError("Both auth_token and projects list must be provided")
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise ValueError("Projects must be a list of GitHub URLs")

    evaluation_id = str(uuid.uuid4())
    logger.info(f"SuperNode handling GitHub project list for evaluation ID: {evaluation_id}")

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

            super_node = getattr(current_app, 'super_node', None)
            for project_dir in cloned_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id, super_node.load_balancer)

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
    
    # Arguments validation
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

            # Run pytest on the specified modules
            logger.info(f"Running pytest on modules: {modules}")
            reportlog_path = os.path.join(project_dir, "report_log.json")
            module_paths = [os.path.join(tests_dir, m) for m in modules]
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
                    timeout=180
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

        # Return the same evaluation_id and echo modules
        return evaluation_id, modules

    except Exception as e:
        logger.exception("Failed to process module specific evaluation request")
        raise


def list_evaluations():
    pass


def get_evaluation(evaluation_id):
    pass
