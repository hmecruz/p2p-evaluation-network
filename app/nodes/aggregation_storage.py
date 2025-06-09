from flask import current_app
import time
from collections import defaultdict
from typing import Dict, Optional
import socket
from app.protocol.protocol import P2PProtocol
from app.protocol.protocol import TimeResponseMessage

from config.logger import get_logger

logger = get_logger(__name__)


class AggregationStorage:
    def __init__(self, super_node):
        # Maps evaluation_id → project_name → module_name → module result
        # Each module result stores pass_count and fail_count
        self.super_node = super_node
        self.results: Dict[str, Dict[str, Dict[str, Dict]]] = defaultdict(
            lambda: defaultdict(dict)
        )

        # Maps evaluation_id → {"executed": int, "running": int, "pending": int}
        self.test_counts: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"executed": 0, "running": 0, "pending": 0}
        )

        # Optional global aggregates
        self.total_fails = 0
        self.total_passes = 0


    def get_all_evaluations_ids(self) -> list[str]:
        """Returns a list of all evaluation IDs known."""
        return list(self.results.keys())

    def add_module_result(
        self,
        evaluation_id: str,
        project_name: str,
        module_name: str,
        pass_count: int,
        fail_count: int,
    ):
        """Store raw pass/fail counts for a single module."""
        self.results[evaluation_id][project_name][module_name] = {
            "pass_count": pass_count,
            "fail_count": fail_count,
        }
        self.total_passes += pass_count
        self.total_fails += fail_count
        logger.info(
            "Added module result: "
            f"evaluation_id={evaluation_id}, project={project_name}, "
            f"module={module_name}, pass_count={pass_count}, fail_count={fail_count}"
        )

    def update_test_counts(
        self,
        evaluation_id: str,
        executed: int,
        running: int,
        pending: int
    ):
        """Accumulate test execution counts for the evaluation."""
        self.test_counts[evaluation_id]["executed"] += executed
        self.test_counts[evaluation_id]["running"] += running
        self.test_counts[evaluation_id]["pending"] += pending

    def get_report(self, evaluation_id: str) -> Optional[Dict]:
        """
        Build and return the full report for a single evaluation:
          - Overall and per-project pass/fail percentages
          - Individual module breakdowns
          - Final grade per project
          - Test counts
          - Duration in seconds
        """
        if evaluation_id not in self.results:
            return None

        project_reports = []
        total_passed = 0
        total_failed = 0

        for project, modules in self.results[evaluation_id].items():
            project_passed = 0
            project_failed = 0
            module_reports = []

            for module, stats in modules.items():
                pass_count = stats["pass_count"]
                fail_count = stats["fail_count"]
                total = pass_count + fail_count
                pass_percentage = (pass_count / total * 100) if total > 0 else 0.0
                fail_percentage = (fail_count / total * 100) if total > 0 else 0.0

                module_reports.append({
                    "module_name": module,
                    "pass_percentage": round(pass_percentage, 2),
                    "fail_percentage": round(fail_percentage, 2),
                })

                project_passed += pass_count
                project_failed += fail_count

            project_total = project_passed + project_failed
            project_pass_percentage = (project_passed / project_total * 100) if project_total > 0 else 0.0
            project_fail_percentage = 100 - project_pass_percentage if project_total > 0 else 0.0

            project_reports.append({
                "project_name": project,
                "pass_percentage": round(project_pass_percentage, 2),
                "fail_percentage": round(project_fail_percentage, 2),
                "module_results": module_reports,
                "final_grade": self.compute_grade(project_passed, project_failed),
            })

            total_passed += project_passed
            total_failed += project_failed

        total_tests = total_passed + total_failed
        overall_pass_percentage = (total_passed / total_tests * 100) if total_tests > 0 else 0.0
        overall_fail_percentage = 100 - overall_pass_percentage if total_tests > 0 else 0.0

        # Calculate duration via helper
        duration = self.get_duration_seconds(evaluation_id)

        return {
            "overall_pass_percentage": round(overall_pass_percentage, 2),
            "overall_fail_percentage": round(overall_fail_percentage, 2),
            "project_results": project_reports,
            "test_counts": self.test_counts[evaluation_id],
            "duration_seconds": round(duration, 2) if duration is not None else None,
        }

    def compute_grade(self, passed: int, failed: int) -> float:
        """Compute a 0-20 grade based on pass ratio."""
        total = passed + failed
        if total == 0:
            return 0.0
        return round((passed / total) * 20, 2)

    def get_duration_seconds(self, evaluation_id: str) -> Optional[float]:
        super_node = self.super_node
        if super_node is None:
            logger.warning(f"[Duration] SuperNode instance not found when computing duration for {evaluation_id}")
            return None

        # Fetch start time
        start_time = super_node.storage.get_evaluation_start_time(evaluation_id)
        if start_time is None:
            logger.warning(f"[Duration] Start time not found for evaluation {evaluation_id}")
            return None
        logger.info(f"[Duration] Start time for {evaluation_id}: {start_time}")

        # Fetch any end time already recorded locally
        max_end = super_node.storage.get_evaluation_end_time(evaluation_id) or 0
        logger.info(f"[Duration] Initial max_end from super-node storage for {evaluation_id}: {max_end}")

        # Query each connected peer for its end time
        for peer_id, info in super_node.peers.items():
            addr = info.get('addr_socket')
            port = info.get('port_socket')
            logger.info(f"[Duration] Querying peer '{peer_id}' at {addr}:{port}")
            if not addr or not port:
                logger.warning(f"[Duration] Skipping peer '{peer_id}' due to missing socket info")
                continue

            try:
                with socket.create_connection((addr, port), timeout=5) as sock:
                    req = P2PProtocol.time_request(super_node.id, evaluation_id)
                    P2PProtocol.send_msg(sock, req)
                    logger.info(f"[Duration] Sent TIME_REQUEST to peer '{peer_id}'")

                    resp = P2PProtocol.recv_msg(sock)
                    logger.info(f"[Duration] Received response from peer '{peer_id}': {resp}")

                    if isinstance(resp, TimeResponseMessage):
                        peer_end = resp.payload.get('end', 0)
                        logger.info(f"[Duration] Peer '{peer_id}' reported end time: {peer_end}")

                        if isinstance(peer_end, (int, float)) and peer_end > 0:
                            old_max = max_end
                            max_end = max(max_end, peer_end)
                            logger.info(f"[Duration] Updated max_end from {old_max} to {max_end}")
                        else:
                            # Peer hasn’t finished, use current time as fallback
                            fallback = time.time()
                            logger.info(f"[Duration] Peer '{peer_id}' end time invalid or zero; using fallback={fallback}")
                            max_end = max(max_end, fallback)
                    else:
                        logger.warning(f"[Duration] Unexpected message type from peer '{peer_id}': {type(resp)}")
            except Exception as e:
                logger.error(f"[Duration] Error querying peer '{peer_id}' at {addr}:{port}: {e}")

        # If still zero, fallback to now
        if max_end == 0:
            fallback = time.time()
            logger.info(f"[Duration] No end times found; using fallback now={fallback}")
            max_end = fallback

        duration = max_end - start_time
        logger.info(f"[Duration] Computed duration for {evaluation_id}: {duration} seconds")
        return duration
        

    def get_global_stats(self) -> Dict[str, int]:
        """
        Returns a summary over all evaluations:
          - total passed tests
          - total failed tests
          - unique projects evaluated
          - total evaluation runs
        """
        failed = 0
        passed = 0
        projects = set()
        evaluations = set()

        for eval_id, projects_dict in self.results.items():
            evaluations.add(eval_id)
            for project, modules in projects_dict.items():
                projects.add(project)
                for module, stats in modules.items():
                    if module != "__project__":
                        failed += stats.get("fail_count", 0)
                        passed += stats.get("pass_count", 0)

        return {
            "failed": failed,
            "passed": passed,
            "projects": len(projects),
            "evaluations": len(evaluations),
        }
