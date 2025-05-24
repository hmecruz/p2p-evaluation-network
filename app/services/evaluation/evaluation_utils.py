import os
import glob
import time
import requests
import subprocess
from config.config import Config
from config.logger import get_logger
from flask import current_app
from ...utils.utils import zip_directory

logger = get_logger(__name__)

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

        # Exclude utility modules
        test_modules = [
            m for m in test_modules
            if os.path.basename(m) not in ("__init__.py", "conftest.py") and
            os.path.basename(m).startswith("test_")
        ]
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


def process_and_store_evaluation(
    evaluation_id: str,
    raw_reports: list[dict],
    modules: list[str],
    project_name: str,
) -> dict:
    """
    Build and store a clean evaluation summary using node_storage.
    """
    storage = getattr(current_app, "super_node_storage", None)
    if not storage:
        raise RuntimeError("No storage configured on current_app")

    # 1) Filter only real test calls
    calls = [
        r for r in raw_reports
        if r.get("$report_type") == "TestReport" and r.get("when") == "call"
    ]

    # 2) For each module, collect its stats
    module_results = []
    stored = storage.get_evaluation(evaluation_id)
    if not stored:
        storage.start_evaluation(evaluation_id, project_name)
        stored = storage.get_evaluation(evaluation_id)

    for mod in modules:
        if "modules" in stored and mod in stored["modules"] and stored["modules"][mod].get("completed"):
            continue

        m_calls = [r for r in calls if mod in r.get("nodeid", "")]
        m_total = len(m_calls)
        m_pass = sum(1 for r in m_calls if r["outcome"] == "passed")
        m_fail = sum(1 for r in m_calls if r["outcome"] == "failed")

        storage.complete_module(evaluation_id, mod, m_pass, m_fail)

        module_results.append({
            "module_name": mod,
            "pass_percentage": round((m_pass / m_total) * 100, 1) if m_total else 0.0,
            "fail_percentage": round((m_fail / m_total) * 100, 1) if m_total else 0.0
        })

    stored = storage.get_evaluation(evaluation_id)

    summary = {
        "evaluation_id": evaluation_id,
        "project_results": [{
            "project_name": stored["project_name"],
            "module_results": module_results
        }],
        "test_counts": {
            "executed": stored["total_tests"],
            "running": 0,
            "pending": 0
        }
    }
    return summary