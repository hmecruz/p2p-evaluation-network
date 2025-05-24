import threading
from datetime import datetime

class NodeStorage:
    """
    Manages storage and retrieval of information.

    Attributes:
        _lock: threading.Lock for thread-safe access
        _evaluations: dict mapping evaluation_id to evaluation record
    """
    def __init__(self, node_address: str):
        self._lock = threading.Lock()
        self._evaluations = {}
        self._node_address = node_address

    def add_evaluation(self, evaluation_id: str, results: dict):
        """
        Add a new evaluation result.

        Args:
            evaluation_id: Unique identifier for the evaluation
            result: The evaluation result dictionary (per API schema)
        """
        summary = self._summarize_results(results)
        record = {
            'timestamp': datetime.utcnow().isoformat(),
            'node': self._node_address,
            'results': results,
            'summary': summary
        }
        with self._lock:
            self._evaluations[evaluation_id] = record

    def get_evaluation(self, evaluation_id: str) -> dict:
        """
        Retrieve a stored evaluation record by its ID.

        Args:
            evaluation_id: Unique identifier for the evaluation

        Returns:
            The evaluation record (with timestamp and result), or None if not found
        """
        with self._lock:
            return self._evaluations.get(evaluation_id)

    def list_evaluations(self) -> list:
        """
        List all stored evaluation IDs in insertion order.

        Returns:
            List of evaluation_id strings
        """
        with self._lock:
            return list(self._evaluations.keys())

    def clear_all(self):
        """
        Clear all stored evaluations.
        """
        with self._lock:
            self._evaluations.clear()

    def get_node_summary(self):
        """
        Return a summary for this node, aggregating all evaluations.
        """
        with self._lock:
            all_failed = all_passed = all_projects = all_modules = 0
            eval_ids = []
            for eid, rec in self._evaluations.items():
                s = rec['summary']
                all_failed += s['failed']
                all_passed += s['passed']
                all_projects += s['projects']
                all_modules += s['modules']
                eval_ids.append(eid)
            return {
                "address": self._node_address,
                "failed": all_failed,
                "passed": all_passed,
                "projects": all_projects,
                "modules": all_modules,
                "evaluations": eval_ids
            }
        
    @staticmethod
    def _summarize_results(results):
        """
        Summarize pytest results for a single evaluation.
        """
        summary = {
            "failed": 0,
            "passed": 0,
            "projects": 1,
            "modules": len(set(r["nodeid"].split("::")[0] for r in results if "nodeid" in r)),
        }
        for r in results:
            if r.get("outcome") == "passed":
                summary["passed"] += 1
            elif r.get("outcome") == "failed":
                summary["failed"] += 1
        return summary
