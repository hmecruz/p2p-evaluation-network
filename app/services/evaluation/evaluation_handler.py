import uuid
import os
import zipfile
import tempfile
import subprocess
from ...protocol.protocol import P2PProtocol
import json
from config.config import Config
from config.logger import get_logger
from flask import current_app
from .evaluation_utils import (
    clone_repo_with_token,
    distribute_projects_to_peers,
    forward_to_super_node,
    process_and_store_evaluation,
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
    Handle POST /evaluation/modules:
    - Extract & run pytest on specified modules
    - Save results in NodeStorage
    - If regular node: send partial via P2P socket
    - If super node: also update AggregationStorage
    Returns (evaluation_id, modules).
    """
    if not file or not evaluation_id or not isinstance(modules, list):
        raise ValueError("file, evaluation_id, and modules (list) are required")

    logger.info(f"Node handling module evaluation: {evaluation_id}")

    # Determine role & storages
    if is_super_node():
        super_node    = current_app.super_node
        node_storage  = super_node.node_storage
        agg_storage   = super_node.aggregation_storage
        sender_id     = super_node.id
        send_socket   = None
    else:
        node          = current_app.node
        node_storage  = node.node_storage
        send_socket   = node.client_socket
        sender_id     = node.id
        agg_storage   = None

    # --- extract & run pytest ---
    raw_reports    = []
    project_name   = None
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = os.path.join(temp_dir, f"{evaluation_id}.zip")
            file.save(zip_path)
            with zipfile.ZipFile(zip_path, 'r') as zf:
                validate_zip_members(zf)
                zf.extractall(temp_dir)

            # project folder
            subdirs = [
                d for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d)) and not d.startswith('.')
            ]
            if not subdirs:
                raise ValueError("No project directory found in the ZIP")
            project_name = subdirs[0]

            # tests directory
            tests_dir = os.path.join(temp_dir, "tests")
            if not os.path.isdir(tests_dir):
                raise ValueError(f"No 'tests/' directory found: {tests_dir}")

            # available modules: only test_*.py, exclude __init__.py & conftest.py
            available_modules = [
                m for m in os.listdir(tests_dir)
                if m.endswith(".py") and m.startswith("test_")
                   and m not in ("__init__.py", "conftest.py")
            ]

            # normalize requested modules, filter out __init__ & conftest
            normalized_modules = [
                os.path.basename(m) for m in modules
                if os.path.basename(m) not in ("__init__.py", "conftest.py")
            ]

            # detect missing
            missing = [m for m in normalized_modules if m not in available_modules]
            if missing:
                raise ValueError(f"Modules not found or invalid: {missing}")

            # run pytest on just those modules
            report_log = os.path.join(temp_dir, "report_log.json")
            cmd = [
                "pytest",
                *[os.path.join(tests_dir, m) for m in normalized_modules],
                "--disable-warnings", "-q",
                f"--report-log={report_log}"
            ]
            subprocess.run(
                cmd,
                cwd=temp_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=180
            )

            # collect raw JSON reports
            if os.path.exists(report_log):
                with open(report_log, "r") as f:
                    for line in f:
                        try:
                            raw_reports.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue

    except Exception:
        logger.exception("Failed to process module evaluation")
        raise

    # --- compute statistics ---
    calls = [
        r for r in raw_reports
        if r.get("$report_type") == "TestReport" and r.get("when") == "call"
    ]

    module_results = []
    proj_pass = proj_fail = 0
    total_exec = total_run = total_pend = 0

    for mod in normalized_modules:
        m_calls = [r for r in calls if mod in r.get("nodeid", "")]
        passed  = sum(1 for r in m_calls if r["outcome"] == "passed")
        failed  = sum(1 for r in m_calls if r["outcome"] == "failed")
        total   = passed + failed

        proj_pass += passed
        proj_fail += failed
        total_exec += total

        module_results.append({
            "module_name":     mod,
            "pass_percentage": round(passed / total * 100, 1) if total else 0.0,
            "fail_percentage": round(failed / total * 100, 1) if total else 0.0,
        })

    # --- store in node storage ---
    # project-level totals (use a special module key or adapt your storage)
        node_storage.store_module_result(
        evaluation_id=evaluation_id,
        project_name=project_name,
        module_name="__project__",
        pass_count=proj_pass,
        fail_count=proj_fail,
        test_counts={"executed": total_exec, "running": total_run, "pending": total_pend}
    )
    # module-level entries
    for mod in module_results:
        count = proj_pass + proj_fail
        node_storage.store_module_result(
            evaluation_id=evaluation_id,
            project_name=project_name,
            module_name=mod["module_name"],
            pass_count=int(mod["pass_percentage"]/100 * count),
            fail_count=int(mod["fail_percentage"]/100 * count),
            test_counts={"executed": total_exec, "running": total_run, "pending": total_pend}
        )
        node_storage.mark_module_submitted(evaluation_id, project_name, mod["module_name"])

    # --- LOGGING AFTER STORAGE ---
    logger.info(
        f"Evaluation {evaluation_id} stored in node_storage:\n"
        f"Project: {project_name}, Pass: {proj_pass}, Fail: {proj_fail}, "
        f"Executed: {total_exec}, Running: {total_run}, Pending: {total_pend}\n"
        f"Modules: {module_results}"
    )

    # --- dispatch (peer) or aggregate (super) ---
    partial = {
        "project_name":   project_name,
        "pass_count":     proj_pass,
        "fail_count":     proj_fail,
        "module_results": module_results,
        "test_counts":    {"executed": total_exec, "running": total_run, "pending": total_pend}
    }

    if not is_super_node():
        msg = P2PProtocol.eval_result(sender_id, evaluation_id, partial)
        P2PProtocol.send_msg(send_socket, msg)
    else:
        agg_storage.start_evaluation(evaluation_id)
        for mod in module_results:
            count = proj_pass + proj_fail
            agg_storage.add_module_result(
                evaluation_id,
                project_name,
                mod["module_name"],
                int(mod["pass_percentage"] / 100 * count),
                int(mod["fail_percentage"] / 100 * count)
            )
        agg_storage.update_test_counts(evaluation_id, total_exec, total_run, total_pend)

    return evaluation_id, normalized_modules

def list_evaluations():
    pass


def get_evaluation(evaluation_id):
    pass
