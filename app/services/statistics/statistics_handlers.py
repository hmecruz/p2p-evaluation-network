import requests
from config.config import Config
from config.logger import get_logger
from flask import current_app
from ..request_parsers.evaluation_parser import parse_forwarded_response
from ..super_node_forwarder import forward_request_to_super_node

logger = get_logger(__name__)

def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"

def get_statistics():
    if is_super_node():
        super_node = getattr(current_app, "super_node", None)
        if not super_node or not hasattr(super_node, "aggregation_storage"):
            logger.error("SuperNode or aggregation_storage not found.")
            return {"error": "SuperNode not available"}, 500

        agg = super_node.aggregation_storage
        all_stats = agg.get_global_stats()

        nodes_stats = []
        # Add SuperNode's own stats
        if hasattr(super_node, "storage"):
            address = f"{super_node.host_http}:{super_node.port_http}"
            nodes_stats.append(super_node.storage.get_stats(address=address))

        # Query each peer's /stats endpoint
        for peer_id, peer_info in getattr(super_node, "peers", {}).items():
            address = f"{peer_info['host_http']}:{peer_info['port_http']}"
            try:
                resp = requests.get(f"http://{address}/stats", timeout=2)
                if resp.status_code == 200:
                    node_stats = resp.json()
                    # If the node returns {"all": ..., "nodes": [...]}, extract the node's own stats
                    if "nodes" in node_stats and node_stats["nodes"]:
                        nodes_stats.append(node_stats["nodes"][0])
                    else:
                        nodes_stats.append({
                            "address": address,
                            "failed": 0,
                            "passed": 0,
                            "projects": 0,
                            "modules": 0,
                            "evaluations": []
                        })
                else:
                    logger.warning(f"Failed to fetch stats from {address}: HTTP {resp.status_code}")
                    nodes_stats.append({
                        "address": address,
                        "failed": 0,
                        "passed": 0,
                        "projects": 0,
                        "modules": 0,
                        "evaluations": []
                    })
            except Exception as e:
                logger.warning(f"Could not reach node {address} for stats: {e}")
                nodes_stats.append({
                    "address": address,
                    "failed": 0,
                    "passed": 0,
                    "projects": 0,
                    "modules": 0,
                    "evaluations": []
                })

        return {
            "all": all_stats,
            "nodes": nodes_stats
        }
    else:
        # Regular node: return its own stats
        node = getattr(current_app, "node", None)
        node_storage = getattr(node, "storage", None)
        address = f"{node.host_http}:{node.port_http}" if node else ""
        if node_storage:
            node_stats = node_storage.get_stats(address=address)
        else:
            node_stats = {
                "address": address,
                "failed": 0,
                "passed": 0,
                "projects": 0,
                "modules": 0,
                "evaluations": []
            }
        return {
            "all": {k: node_stats[k] for k in ["failed", "passed", "projects", "evaluations"]},
            "nodes": [node_stats]
        }
    
