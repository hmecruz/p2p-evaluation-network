import requests
from config.config import Config
from config.logger import get_logger
from flask import current_app

logger = get_logger(__name__)

def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def get_statistics():
    if is_super_node():
        super_node = getattr(current_app, 'super_node', None)
        if super_node is None:
            logger.error("SuperNode instance is not available in current_app")
            raise RuntimeError("SuperNode instance not found")
        
        nodes_stats = []

        # Gather stats from each peer via HTTP
        for peer_id, peer in super_node.peers.items():
            address = f"{peer['host_http']}:{peer['port_http']}"
            try:
                url = f"http://{peer['host_http']}:{peer['port_http']}/stats"
                resp = requests.get(url, timeout=2)
                if resp.status_code == 200:
                    peer_stats = resp.json()
                    # Use the first (and only) node in the peer's "nodes" list
                    node_stat = peer_stats["nodes"][0]
                    node_stat["address"] = address
                    nodes_stats.append(node_stat)
                else:
                    nodes_stats.append({
                        "address": address,
                        "failed": 0,
                        "passed": 0,
                        "projects": 0,
                        "modules": 0,
                        "evaluations": []
                    })
            except Exception as e:
                logger.error(f"Failed to fetch stats from peer {address}: {e}")
                nodes_stats.append({
                    "address": address,
                    "failed": 0,
                    "passed": 0,
                    "projects": 0,
                    "modules": 0,
                    "evaluations": []
                })

        # Add SuperNode's own stats
        node_storage = getattr(super_node, "node_storage", None)
        peer_failed = 0
        peer_passed = 0
        peer_projects = set()
        peer_modules = set()
        peer_evaluations = set()
        if node_storage:
            for eval_id, projects in node_storage._storage.items():
                peer_evaluations.add(eval_id)
                for project, pdata in projects.items():
                    peer_projects.add(project)
                    peer_failed += pdata.get("fail_count", 0)
                    peer_passed += pdata.get("pass_count", 0)
                    for module in pdata.get("module_results", {}):
                        peer_modules.add(module)
        nodes_stats.append({
            "address": f"{super_node.host_http}:{super_node.port_http}",
            "failed": peer_failed,
            "passed": peer_passed,
            "projects": len(peer_projects),
            "modules": len(peer_modules),
            "evaluations": list(peer_evaluations)
        })

        # --- GLOBAL STATS FROM AGGREGATION STORAGE ---
        agg = getattr(super_node, "aggregation_storage", None)
        all_failed = 0
        all_passed = 0
        all_projects = set()
        all_evaluations = set()
        if agg:
            for eval_id, projects in agg.results.items():
                all_evaluations.add(eval_id)
                for project, modules in projects.items():
                    all_projects.add(project)
                    for module, stats in modules.items():
                        all_passed += stats.get("pass_count", 0)
                        all_failed += stats.get("fail_count", 0)

        stats = {
            "all": {
                "failed": all_failed,
                "passed": all_passed,
                "projects": len(all_projects),
                "evaluations": len(all_evaluations)
            },
            "nodes": nodes_stats
        }
        return stats

    else:
        # Regular node: return only its own stats
        node = getattr(current_app, 'node', None)
        if node is None:
            logger.error("Node instance is not available in current_app")
            raise RuntimeError("Node instance not found")
        node_storage = getattr(node, "node_storage", None)
        peer_failed = 0
        peer_passed = 0
        peer_projects = set()
        peer_modules = set()
        peer_evaluations = set()
        if node_storage:
            for eval_id, projects in node_storage._storage.items():
                peer_evaluations.add(eval_id)
                for project, pdata in projects.items():
                    peer_projects.add(project)
                    peer_failed += pdata.get("fail_count", 0)
                    peer_passed += pdata.get("pass_count", 0)
                    for module in pdata.get("module_results", {}):
                        peer_modules.add(module)
        stats = {
            "all": {
                "failed": peer_failed,
                "passed": peer_passed,
                "projects": len(peer_projects),
                "evaluations": len(peer_evaluations)
            },
            "nodes": [{
                "address": f"{node.host_http}:{node.port_http}",
                "failed": peer_failed,
                "passed": peer_passed,
                "projects": len(peer_projects),
                "modules": len(peer_modules),
                "evaluations": list(peer_evaluations)
            }]
        }
        return stats



def forward_to_super_node():
    super_host_http = Config.SUPER_PEER_HOST_HTTP
    super_port_http = Config.SUPER_PEER_PORT_HTTP
    url = f"http://{super_host_http}:{super_port_http}/stats"

    try:
        response = requests.get(url)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Failed to submit evaluation to SuperNode: {e}")
        raise