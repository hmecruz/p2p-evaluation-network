from typing import List, Dict, Any
from threading import Lock


class NodeStorage:
    """
    NodeStorage is responsible for storing all evaluation-related data for a node,
    including the super node.

    Stored Data:
    - evaluations: A dictionary mapping evaluation_id to evaluation result.
    - handled_evaluations: A list of all evaluation_ids this node handled.

    Evaluation Result Structure Example:
    {
        "evaluation_id": "eval_123",
        "project_results": [
            {
                "project_name": "cd_chat_server_1234",
                "module_results": [
                    {
                        "module_name": "module_name_1",
                        "pass_percentage": 95,
                        "fail_percentage": 5
                    }
                ],
            }
        ],
        "test_counts": {
            "executed": 124,
            "running": 3,
            "pending": 5
        },
    }
    """

    def __init__(self):
        self.evaluations: Dict[str, Dict[str, Any]] = {}
        self.handled_evaluations: List[str] = []
        self.lock = Lock()

    def save_evaluation_result(self, evaluation_id: str, result: Dict[str, Any]):
        with self.lock:
            self.evaluations[evaluation_id] = result
            if evaluation_id not in self.handled_evaluations:
                self.handled_evaluations.append(evaluation_id)

    def get_evaluation_result(self, evaluation_id: str) -> Dict[str, Any] | None:
        with self.lock:
            return self.evaluations.get(evaluation_id)

    def get_all_handled_evaluations(self) -> List[str]:
        with self.lock:
            return list(self.handled_evaluations)

    def get_all_evaluation_results(self) -> List[Dict[str, Any]]:
        with self.lock:
            return list(self.evaluations.values())
