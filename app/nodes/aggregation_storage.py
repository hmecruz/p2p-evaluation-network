import time
from collections import defaultdict
from typing import Dict, Optional

from config.logger import get_logger

logger = get_logger(__name__)

class AggregationStorage:
    def __init__(self):
        # Maps evaluation_id → project_name → module_name → module result
        # Each module result stores pass_count and fail_count
        self.results: Dict[str, Dict[str, Dict[str, Dict]]] = defaultdict(
            lambda: defaultdict(dict)
        )

        # Maps evaluation_id → {"executed": int, "running": int, "pending": int}
        self.test_counts: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"executed": 0, "running": 0, "pending": 0}
        )
        self.total_fails = 0
        self.total_passes = 0

        # Maps evaluation_id → start_time
        # Maps evaluation_id → end_time
        self.start_times: Dict[str, float] = {}
        self.end_times: Dict[str, float] = {}

    def start_evaluation(self, evaluation_id: str):
        self.start_times[evaluation_id] = time.time()

    def finish_evaluation(self, evaluation_id: str):
        self.end_times[evaluation_id] = time.time()

    def get_all_evaluations_ids(self) -> list[str]:
        """Returns a list of all evaluation IDs."""
        return list(self.results.keys())
        
    def add_module_result(
        self,
        evaluation_id: str,
        project_name: str,
        module_name: str,
        pass_count: int,
        fail_count: int,
    ):
        self.results[evaluation_id][project_name][module_name] = {
            "pass_count": pass_count,
            "fail_count": fail_count,
        }
        self.total_passes += pass_count
        self.total_fails += fail_count
        logger.info("Added module result: "
                     f"evaluation_id={evaluation_id}, project={project_name}, "
                     f"module={module_name}, pass_count={pass_count}, fail_count={fail_count}")

    def update_test_counts(
        self, evaluation_id: str, executed: int, running: int, pending: int
    ):
        self.test_counts[evaluation_id]["executed"] += executed
        self.test_counts[evaluation_id]["running"] += running
        self.test_counts[evaluation_id]["pending"] += pending

    def get_report(self, evaluation_id: str) -> Optional[Dict]:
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

        duration = 0.0
        if evaluation_id in self.start_times and evaluation_id in self.end_times:
            duration = self.end_times[evaluation_id] - self.start_times[evaluation_id]

        return {
            "overall_pass_percentage": round(overall_pass_percentage, 2),
            "overall_fail_percentage": round(overall_fail_percentage, 2),
            "project_results": project_reports,
            "test_counts": self.test_counts[evaluation_id],
            "duration_seconds": round(duration, 2),
        }

    def compute_grade(self, passed: int, failed: int) -> float:
        total = passed + failed
        if total == 0:
            return 0.0
        # Grade scale: 0-20 based on pass ratio
        return round((passed / total) * 20, 2)
    
    def get_global_stats(self):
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
            "evaluations": len(evaluations)
        }
