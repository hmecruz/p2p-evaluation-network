import time
from threading import Lock

class SuperNodeStorage:
    def __init__(self):
        # Protect access in case of concurrent writes
        self._storage = {}
        self._lock = Lock()

    def start_evaluation(self, evaluation_id, project_name):
        with self._lock:
            self._storage[evaluation_id] = {
                "project_name": project_name,
                "modules": {},
                "total_tests": 0,
                "passed_tests": 0,
                "failed_tests": 0,
                "start_time": time.time(),
                "end_time": None,
            }

    def complete_module(self, evaluation_id, module_name, passed, failed):
        with self._lock:
            if evaluation_id not in self._storage:
                raise KeyError(f"Evaluation ID {evaluation_id} not initialized.")

            mod_data = {
                "passed": passed,
                "failed": failed,
                "total": passed + failed,
            }

            self._storage[evaluation_id]["modules"][module_name] = mod_data
            self._storage[evaluation_id]["passed_tests"] += passed
            self._storage[evaluation_id]["failed_tests"] += failed
            self._storage[evaluation_id]["total_tests"] += passed + failed

    def end_evaluation(self, evaluation_id):
        with self._lock:
            if evaluation_id in self._storage:
                self._storage[evaluation_id]["end_time"] = time.time()

    def get_evaluation(self, evaluation_id):
        with self._lock:
            return self._storage.get(evaluation_id)

    def list_evaluations(self):
        with self._lock:
            return list(self._storage.keys())