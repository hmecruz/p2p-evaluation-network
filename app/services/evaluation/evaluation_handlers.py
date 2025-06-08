import uuid
import os
import zipfile
import tempfile
from flask import current_app

from .evaluation_utils import (
    clone_repo_with_token,
    distribute_projects_to_peers,
    get_node_context,
    extract_and_validate_zip,
    validate_requested_modules,
    run_pytest_on_modules,
    compute_test_statistics,
    store_results,
)
from ..super_node_forwarder import forward_request_to_super_node
from ..request_parsers.evaluation_parser import parse_forwarded_response
from ...utils.zip_utils import validate_zip_members
from config.config import Config
from config.logger import get_logger


logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def submit_evaluation_handler_zip(file):
    logger.info("Received ZIP evaluation submission.")

    if not is_super_node():
        node = getattr(current_app, "node", None)
        current_app.node.storage.set_evaluation_end_time(evaluation_id, 0)
        super_host_http = current_app.config['SUPER_PEER_HOST_HTTP']
        super_port_http = current_app.config['SUPER_PEER_PORT_HTTP']
        logger.info(f"Forwarding ZIP to SuperNode at {super_host_http}:{super_port_http}")

        files = {'file': (file.filename, file.stream, file.content_type)}
        response = forward_request_to_super_node(
            endpoint="/evaluation",
            method="POST",
            files=files
        )
        return parse_forwarded_response(response, "evaluation_id", "submit evaluation")

    if not file:
        raise ValueError("No ZIP file was provided in the request")

    evaluation_id = str(uuid.uuid4())
    logger.info(f"SuperNode handling ZIP evaluation ID: {evaluation_id}")

    current_app.super_node.storage.set_evaluation_start_time(evaluation_id)
    current_app.super_node.storage.set_evaluation_end_time(evaluation_id, 0)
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

            project_dirs = [
                os.path.join(temp_dir, d)
                for d in os.listdir(temp_dir)
                if os.path.isdir(os.path.join(temp_dir, d))
            ]

            if not project_dirs:
                logger.warning("No valid project directories found in the ZIP")
                raise ValueError("No project directories found in the ZIP file")

            logger.info(f"Found {len(project_dirs)} project(s) to evaluate.")

            super_node = getattr(current_app, 'super_node', None)
            if super_node is None:
                logger.error("SuperNode instance is not available in current_app")
                raise RuntimeError("SuperNode instance not found")

            for project_dir in project_dirs:
                distribute_projects_to_peers(project_dir, evaluation_id, super_node.load_balancer)

            return evaluation_id

    except Exception as e:
        logger.exception(f"Unhandled error during ZIP evaluation processing: {e}")
        raise

def submit_evaluation_handler_token(auth_token, projects):
    logger.info("Received GitHub evaluation submission with auth token.")

    if not is_super_node():
        super_host_http = current_app.config['SUPER_PEER_HOST_HTTP']
        super_port_http = current_app.config['SUPER_PEER_PORT_HTTP']
        logger.info(f"Node is not SuperNode. Forwarding GitHub evaluation request to SuperNode at {super_host_http}:{super_port_http}")
        
        json_data = {"auth_token": auth_token, "projects": projects}
        response = forward_request_to_super_node(
            endpoint="/evaluation/token",
            method="POST",
            json=json_data
        )
        return parse_forwarded_response(response, "evaluation_id", "submit evaluation")

    # Arguments validation
    if not auth_token or not projects:
        raise ValueError("Both auth_token and projects list must be provided")
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise ValueError("Projects must be a list of GitHub URLs")

    evaluation_id = str(uuid.uuid4())
    logger.info(f"SuperNode handling GitHub project list for evaluation ID: {evaluation_id}")

    current_app.super_node.storage.set_evaluation_start_time(evaluation_id)
    current_app.super_node.storage.set_evaluation_end_time(evaluation_id, 0)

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

    node_context = get_node_context()

    # Extract ZIP, validate, and prepare project info
    project_name, tests_dir = extract_and_validate_zip(file, evaluation_id)

    # Validate and normalize requested test modules
    normalized_modules = validate_requested_modules(modules, tests_dir)

    # Run pytest and collect raw JSON reports
    raw_reports = run_pytest_on_modules(tests_dir, normalized_modules)

    # Parse reports and compute pass/fail statistics
    module_results, proj_pass, proj_fail, total_exec, total_run, total_pend = compute_test_statistics(raw_reports, normalized_modules)

    # Store results in node storage
    store_results(
        node_context['node_storage'],
        evaluation_id,
        project_name,
        module_results,
        proj_pass,
        proj_fail,
        total_exec,
        total_run,
        total_pend
    )

    logger.info(
        f"Evaluation {evaluation_id} stored in node_storage:\n"
        f"Project: {project_name}, Pass: {proj_pass}, Fail: {proj_fail}, "
        f"Executed: {total_exec}, Running: {total_run}, Pending: {total_pend}\n"
        f"Modules: {module_results}"
    )

    
    if is_super_node():
        from app.protocol.protocol import P2PProtocol
        node = getattr(current_app, "super_node", None)
        if node:
            partial_result = {
                "project_name": project_name,
                "pass_count": proj_pass,
                "fail_count": proj_fail,
                "module_results": module_results,
                "test_counts": {
                    "executed": total_exec,
                    "running": total_run,
                    "pending": total_pend
                }
            }
            msg = P2PProtocol.eval_result(
                sender_id=node.id,
                evaluation_id=evaluation_id,
                partial_result=partial_result
            )
            # Directly call the handler to aggregate own results
            node.handle_evaluation_result(msg, None)

            current_app.node.storage.set_evaluation_end_time(evaluation_id)
        else:
            logger.error("SuperNode instance not found in current_app for aggregation.")

    if not is_super_node():
        from app.protocol.protocol import P2PProtocol
        node = getattr(current_app, "node", None)
        if node and node.client_socket:
            # Prepare partial_result in the format expected by EvalResultMessage
            partial_result = {
                "project_name": project_name,
                "pass_count": proj_pass,
                "fail_count": proj_fail,
                "module_results": module_results,
                "test_counts": {
                    "executed": total_exec,
                    "running": total_run,
                    "pending": total_pend
                }
            }
            msg = P2PProtocol.eval_result(
                sender_id=node.id,
                evaluation_id=evaluation_id,
                partial_result=partial_result
            )
            P2PProtocol.send_msg(node.client_socket, msg)
            logger.info(f"Sent EVAL_RESULT for {project_name} to SuperNode.")
            current_app.node.storage.set_evaluation_end_time(evaluation_id)
        else:
            logger.error("No connection to SuperNode available for sending evaluation results.")

    return evaluation_id, normalized_modules


def list_evaluations_handler():
    if not is_super_node():
        super_host_http = current_app.config['SUPER_PEER_HOST_HTTP']
        super_port_http = current_app.config['SUPER_PEER_PORT_HTTP']
        logger.info(f"Node is not SuperNode. Forwarding evaluation list request to SuperNode at {super_host_http}:{super_port_http}")
        
        response = forward_request_to_super_node(
            endpoint="/evaluation",
            method="GET"
        )
        logger.info(f"Forwarded response status: {getattr(response, 'status_code', None)}")
        parsed = parse_forwarded_response(response, is_list=True)
        logger.info(f"Parsed forwarded response: {parsed}")
        return parsed

    super_node = getattr(current_app, 'super_node', None)
    if super_node is None:
        logger.error("SuperNode instance is not available in current_app")
        raise RuntimeError("SuperNode instance not found")

    eval_ids = super_node.aggregation_storage.get_all_evaluations_ids()
    logger.info(f"SuperNode evaluation IDs: {eval_ids}")
    return eval_ids


def get_evaluation_handler(evaluation_id):
    if not is_super_node():
        super_host_http = current_app.config['SUPER_PEER_HOST_HTTP']
        super_port_http = current_app.config['SUPER_PEER_PORT_HTTP']
        logger.info(f"Node is not SuperNode. Forwarding evaluation request to SuperNode at {super_host_http}:{super_port_http}")
        
        response = forward_request_to_super_node(
            endpoint=f"/evaluation/{evaluation_id}",
            method="GET"
        )
        return parse_forwarded_response(response, context="get evaluation")
        
    super_node = getattr(current_app, 'super_node', None)
    if super_node is None:
        logger.error("SuperNode instance is not available in current_app")
        raise RuntimeError("SuperNode instance not found")

    return super_node.aggregation_storage.get_report(evaluation_id)
