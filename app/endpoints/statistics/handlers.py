from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)

def get_statistics():
    """Returns aggregated statistics and per-node statistics."""
    statistics = {
        "all": {
            "failed": 2,
            "passed": 30,
            "projects": 2,
            "evaluations": 3
        },
        "nodes": [
            {
                "address": "192.168.1.100:7000",
                "failed": 2,
                "passed": 10,
                "projects": 1,
                "modules": 1,
                "evaluations": [12345]
            },
            {
                "address": "192.168.1.11:7003",
                "failed": 0,
                "passed": 5,
                "projects": 1,
                "modules": 1,
                "evaluations": [67890]
            }
        ]
    }
    return statistics
