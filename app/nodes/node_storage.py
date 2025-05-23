import threading
from datetime import datetime

class NodeStorage:
    """
    Manages storage and retrieval of information.

    Attributes:
        _lock: threading.Lock for thread-safe access
        _evaluations: dict mapping evaluation_id to evaluation record
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._evaluations = {}

    def add_evaluation(self, evaluation_id: str, result: dict):
        """
        Add a new evaluation result.

        Args:
            evaluation_id: Unique identifier for the evaluation
            result: The evaluation result dictionary (per API schema)
        """
        record = {
            'timestamp': datetime.utcnow().isoformat(),
            'result': result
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
