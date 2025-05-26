import os
import glob
import requests
import subprocess
import tempfile
import zipfile
import json
import shutil
from ...protocol.protocol import P2PProtocol
from config.config import Config
from config.logger import get_logger
from flask import current_app
from ...utils.zip_utils import zip_directory, validate_zip_members

logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def forward_to_super_node(**kwargs):
    super_http_addr = Config.SUPER_PEER_HOST_HTTP
    super_http_port = Config.SUPER_PEER_PORT_HTTP
    url = f"http://{super_http_addr}:{super_http_port}/evaluation"

    try:
        if kwargs.get("file"):
            files = {'file': kwargs["file"]}
            response = requests.post(url, files=files)
        else:
            # Filter out None values from kwargs for JSON payload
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

    # Insert token into URL if provided
    tokenized_url = repo_url
    if token:
        tokenized_url = repo_url.replace("https://", f"https://{token}@", 1)

    try:
        result = subprocess.run(
            ["git", "clone", tokenized_url, destination],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60
        )
        logger.info(f"Cloned {repo_url} to {destination}")
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode().strip() if e.stderr else str(e)
        logger.error(f"Git clone failed for {repo_url}: {error_msg}")
        raise


def distribute_projects_to_peers(project_path: str, evaluation_id: str, load_balancer):    
    """Distribute test modules in the given project to available peers"""
    logger.info(f"Distributing evaluation ID {evaluation_id}")
    
    try:
        assignments = []

        # Path to the tests directory inside the project
        tests_path = os.path.join(project_path, "tests")

        if not os.path.isdir(tests_path):
            msg = f"No 'tests' directory found in project path: {project_path}"
            logger.warning(msg)
            raise FileNotFoundError(msg)

        # Find all Python test modules (*.py) inside tests directory
        test_modules = glob.glob(os.path.join(tests_path, "*.py"))

        # Filter out utility modules and non-test files
        test_modules = [
            m for m in test_modules
            if os.path.basename(m) not in ("__init__.py", "conftest.py")
        ]

        if not test_modules:
            msg = f"No test modules found in {tests_path}"
            logger.warning(msg)
            raise FileNotFoundError(msg)

        # Assign each test module to a peer chosen by the load balancer
        for test_module in test_modules:
            peer = load_balancer.select_server()
            if not peer:
                msg = f"No available peers to assign test module: {test_module}"
                logger.error(msg)
                raise ValueError(msg)

            logger.info(f"Assigning test module {os.path.basename(test_module)} to peer {peer}")
            assignments.append({
                "test_module": test_module,
                "peer": peer
            })

        # Send the assigned work to peers for execution
        send_work_to_peers(project_path, assignments, evaluation_id)

    except Exception as e:
        logger.exception(f"Error in distribute_projects_to_peers: {e}")
        raise


def send_work_to_peers(project_path: str, assignments: list, evaluation_id: str):
    """Send the zipped project and assigned test modules to each peer's evaluation endpoint."""

    logger.info(f"Sending test module assignments for evaluation ID {evaluation_id}")

    # Group assigned test modules by peer
    peer_modules = {}
    for assignment in assignments:
        peer = assignment["peer"]  # peer is a tuple (host, port)
        peer_modules.setdefault(peer, []).append(assignment["test_module"])

    # Create a zip archive of the project directory
    zip_path = zip_directory(project_path)
    logger.info(f"Created zip archive for project at {zip_path}")

    for peer, modules in peer_modules.items():
        peer_host, peer_port = peer
        
        # TODO REMOVE THIS WHEN LOAD BALANCER IS FIXED
        peer_host = current_app.config['HOST_HTTP']
        peer_port = current_app.config['PORT_HTTP']

        url = f"http://{peer_host}:{peer_port}/evaluation/modules"
        logger.info(f"Sending {len(modules)} module(s) to peer {peer_host}:{peer_port} for evaluation {evaluation_id}")
        try:
            with open(zip_path, 'rb') as f:
                files = {'file': ('project.zip', f, 'application/zip')}
                data = {
                    'evaluation_id': evaluation_id,
                    'modules': modules  # sent as multiple modules[] fields
                }

                response = requests.post(url, files=files, data=data)

            logger.info(f"Response from peer {peer_host}:{peer_port}: {response.status_code} - {response.text}")

            if response.status_code == 200:
                logger.info(f"Dispatched {len(modules)} module(s) to peer {peer} successfully.")
            else:
                logger.error(f"Failed to send modules to {peer}: {response.status_code} - {response.text}")

        except requests.RequestException as e:
            logger.error(f"RequestException sending modules to {peer}: {e}")
        except Exception as e:
            logger.exception(f"Unexpected error sending modules to {peer}")

    # Cleanup: delete the temporary zip file
    try:
        os.remove(zip_path)
        logger.info(f"Deleted temporary zip file {zip_path}")
    except Exception as cleanup_error:
        logger.warning(f"Failed to delete temporary zip file: {cleanup_error}")


def get_node_context():
    """Determine if current node is super or regular, and return related context."""
    if is_super_node():
        super_node = current_app.super_node
        return {
            'node_storage': super_node.node_storage,
            'sender_id': super_node.id,
            'send_socket': None,
            'is_super': True,
        }
    else:
        node = current_app.node
        return {
            'node_storage': node.node_storage,
            'sender_id': node.id,
            'send_socket': node.client_socket,
            'is_super': False,
        }


def extract_and_validate_zip(file, evaluation_id):
    temp_dir = tempfile.mkdtemp()
    try:
        zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
        file.save(zip_path)
        logger.info(f"Saved uploaded ZIP to {zip_path}")

        with zipfile.ZipFile(zip_path, 'r') as zf:
            validate_zip_members(zf)
            zf.extractall(temp_dir)

        subdirs = [
            d for d in os.listdir(temp_dir)
            if os.path.isdir(os.path.join(temp_dir, d)) and not d.startswith('.')
        ]
        logger.info(f"Found subdirectories in extraction dir: {subdirs}")

        if not subdirs:
            raise ValueError("No project directory found in the ZIP")
        project_name = subdirs[0]

        tests_dir = os.path.join(temp_dir, project_name, "tests")
        logger.info(f"Looking for tests directory at: {tests_dir}")
        if not os.path.isdir(tests_dir):
            raise ValueError(f"No 'tests/' directory found: {tests_dir}")

        return project_name, tests_dir

    except Exception:
        logger.exception("Failed to extract and validate ZIP")
        # Cleanup if needed
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def validate_requested_modules(requested_modules, tests_dir):
    """Normalize requested modules and verify they exist in tests_dir."""
    available_modules = [
        m for m in os.listdir(tests_dir)
        if m.endswith(".py") and m not in ("__init__.py", "conftest.py")
    ]

    normalized_modules = [os.path.basename(m) for m in requested_modules if os.path.basename(m) not in ("__init__.py", "conftest.py")]

    missing = [m for m in normalized_modules if m not in available_modules]
    if missing:
        raise ValueError(f"Modules not found or invalid: {missing}")

    return normalized_modules


def run_pytest_on_modules(tests_dir, modules):
    """Run pytest on specified modules and return raw JSON report lines."""
    raw_reports = []
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            report_log = os.path.join(temp_dir, "report_log.json")
            cmd = [
                "pytest",
                *[os.path.join(tests_dir, m) for m in modules],
                "--disable-warnings", "-q",
                f"--report-log={report_log}"
            ]
            subprocess.run(cmd, cwd=temp_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)

            if os.path.exists(report_log):
                with open(report_log, "r") as f:
                    for line in f:
                        try:
                            raw_reports.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
    except Exception:
        logger.exception("Failed to run pytest on modules")
        raise

    return raw_reports


def compute_test_statistics(raw_reports, normalized_modules):
    """Parse raw reports and compute pass/fail percentages per module and overall."""
    calls = [r for r in raw_reports if r.get("$report_type") == "TestReport" and r.get("when") == "call"]

    module_results = []
    proj_pass = proj_fail = 0
    total_exec = total_run = total_pend = 0  # placeholders, running/pending not computed here

    for mod in normalized_modules:
        m_calls = [r for r in calls if mod in r.get("nodeid", "")]
        passed = sum(1 for r in m_calls if r["outcome"] == "passed")
        failed = sum(1 for r in m_calls if r["outcome"] == "failed")
        total = passed + failed

        proj_pass += passed
        proj_fail += failed
        total_exec += total

        module_results.append({
            "module_name": mod,
            "pass_percentage": round(passed / total * 100, 1) if total else 0.0,
            "fail_percentage": round(failed / total * 100, 1) if total else 0.0,
        })

    return module_results, proj_pass, proj_fail, total_exec, total_run, total_pend


def store_results(node_storage, evaluation_id, project_name, module_results, proj_pass, proj_fail, total_exec, total_run, total_pend):
    """Store project-level and module-level results in node storage."""
    node_storage.store_module_result(
        evaluation_id=evaluation_id,
        project_name=project_name,
        module_name="__project__",
        pass_count=proj_pass,
        fail_count=proj_fail,
        test_counts={"executed": total_exec, "running": total_run, "pending": total_pend}
    )
    count = proj_pass + proj_fail
    for mod in module_results:
        node_storage.store_module_result(
            evaluation_id=evaluation_id,
            project_name=project_name,
            module_name=mod["module_name"],
            pass_count=int(mod["pass_percentage"] / 100 * count),
            fail_count=int(mod["fail_percentage"] / 100 * count),
            test_counts={"executed": total_exec, "running": total_run, "pending": total_pend}
        )
        node_storage.mark_module_submitted(evaluation_id, project_name, mod["module_name"])
