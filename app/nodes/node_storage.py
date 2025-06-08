from typing import Dict, Optional, Tuple
import threading
import time
from config.logger import get_logger

logger = get_logger(__name__)

class NodeStorage:
    def __init__(self):
        # Structure:
        # {
        #   evaluation_id: {
        #     project_name: {
        #       "pass_count": int,
        #       "fail_count": int,
        #       "module_results": {
        #          module_name: {
        #              "pass_percentage": float,
        #              "fail_percentage": float,
        #              "test_counts": Dict[str, int],
        #              "submitted": bool
        #          }
        #       }
        #     }
        #   }
        # }
        self._storage: Dict[str, Dict[str, Dict]] = {}
        self._lock = threading.Lock()
        self.start_times: Dict[str, float] = {}
        self.end_times: Dict[str, float] = {}

    def store_module_result(
        self,
        evaluation_id: str,
        project_name: str,
        module_name: str,
        pass_count: int,
        fail_count: int,
        test_counts: Dict[str, int],
    ):
        """Store the result of a completed module test run, including updating project totals."""
        with self._lock:
            logger.info(f"Storing result: eval={evaluation_id}, project={project_name}, module={module_name}, pass={pass_count}, fail={fail_count}")
            eval_data = self._storage.setdefault(evaluation_id, {})
            project_data = eval_data.setdefault(project_name, {
                "pass_count": 0,
                "fail_count": 0,
                "module_results": {}
            })

            # Calculate percentages for the module
            total = pass_count + fail_count
            pass_percentage = (pass_count / total * 100) if total > 0 else 0.0
            fail_percentage = (fail_count / total * 100) if total > 0 else 0.0

            # Store module-level results
            project_data["module_results"][module_name] = {
                "pass_percentage": pass_percentage,
                "fail_percentage": fail_percentage,
                "test_counts": test_counts,
                "pass_count": pass_count,
                "fail_count": fail_count,
                "submitted": False,
            }

    def mark_module_submitted(self, evaluation_id: str, project_name: str, module_name: str):
        """Mark the module result as sent to the super node."""
        with self._lock:
            try:
                self._storage[evaluation_id][project_name]["module_results"][module_name]["submitted"] = True
            except KeyError:
                pass

    def get_unsubmitted_results(self) -> Dict[str, Dict[str, Dict]]:
        """Retrieve all module results that haven't been submitted yet."""
        with self._lock:
            result = {}
            for eval_id, projects in self._storage.items():
                for project, pdata in projects.items():
                    for module, data in pdata.get("module_results", {}).items():
                        if not data.get("submitted", False):
                            result.setdefault(eval_id, {}).setdefault(project, {}).setdefault("module_results", {})[module] = data
                    # Also include project-level pass/fail counts
                    if eval_id in result and project in result[eval_id]:
                        result[eval_id][project]["pass_count"] = pdata["pass_count"]
                        result[eval_id][project]["fail_count"] = pdata["fail_count"]
            return result

    def get_all_results_for_evaluation(self, evaluation_id: str) -> Optional[Dict[str, Dict]]:
        """Return all project/module results for a specific evaluation."""
        with self._lock:
            return self._storage.get(evaluation_id)

    def clear_evaluation(self, evaluation_id: str):
        """Remove evaluation data (optional cleanup after submission)."""
        with self._lock:
            self._storage.pop(evaluation_id, None)

    def has_pending_results(self, evaluation_id: str) -> bool:
        """Check if there are any unsubmitted modules for an evaluation."""
        with self._lock:
            for project in self._storage.get(evaluation_id, {}).values():
                for module_data in project.get("module_results", {}).values():
                    if not module_data.get("submitted", False):
                        return True
            return False

    def set_evaluation_start_time(self, evaluation_id: str):
        """Record the moment an evaluation began."""
        self.start_times[evaluation_id] = time.time()

    def set_evaluation_end_time(self, evaluation_id: str, value: Optional[float] = None):
        """Record the moment an evaluation finished."""
        self.end_times[evaluation_id] = value if value is not None else time.time()

    def get_evaluation_time(self, evaluation_id: str) -> Tuple[Optional[float], Optional[float]]:
        """Return (start, end) timestamps for this evaluation, if any."""
        try:
            return (
                self.start_times.get(evaluation_id),
                self.end_times.get(evaluation_id),
            )
        except Exception as e:
            return None, None
        
    def get_evaluation_start_time(self, evaluation_id: str) -> Optional[float]:
        """Return the start time for a specific evaluation."""
        return self.start_times.get(evaluation_id, None)
    
    def get_evaluation_end_time(self, evaluation_id: str) -> Optional[float]:
        """Return the end time for a specific evaluation."""
        return self.end_times.get(evaluation_id, None)
        
    def get_stats(self, address: str = "") -> dict:
        """
        Returns a dict with node stats:
        {
            "address": ...,
            "failed": ...,
            "passed": ...,
            "projects": ...,
            "modules": ...,
            "evaluations": [...]
        }
        """
        with self._lock:
            failed = 0
            passed = 0
            projects = set()
            modules = set()
            evaluations = set(self._storage.keys())
            for eval_id, projects_data in self._storage.items():
                for project, pdata in projects_data.items():
                    projects.add(project)
                    for module, mod_result in pdata.get("module_results", {}).items():
                        if module != "__project__":
                            modules.add(module)
                            passed += mod_result.get("pass_count", 0)
                            failed += mod_result.get("fail_count", 0)
            return {
                "address": address,
                "failed": failed,
                "passed": passed,
                "projects": len(projects),
                "modules": len(modules),
                "evaluations": list(evaluations)
            }
