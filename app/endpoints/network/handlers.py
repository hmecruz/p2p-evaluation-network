from config.logger import get_logger

# Logging setup
logger = get_logger(__name__)

def get_network_connections():
    """Returns a map of all known P2P nodes and their connected peers."""
    network_connections = {
        "192.168.1.100:7000": ["192.168.1.100:7001", "192.168.1.100:7002"],
        "192.168.1.100:7001": ["192.168.1.100:7000"],
        "192.168.1.100:7002": ["192.168.1.100:7000", "192.168.1.11:7003"],
        "192.168.1.11:7003": ["192.168.1.100:7002"]
    }
    return network_connections
