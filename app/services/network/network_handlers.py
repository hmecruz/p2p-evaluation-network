from flask import current_app
from ..super_node_forwarder import forward_request_to_super_node
from config.config import Config
from config.logger import get_logger
from ..request_parsers.evaluation_parser import parse_forwarded_response


logger = get_logger(__name__)


def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"

def get_network_connection():
    if not is_super_node():
        super_host_http = current_app.config['SUPER_PEER_HOST_HTTP']
        super_port_http = current_app.config['SUPER_PEER_PORT_HTTP']
        logger.info(f"Node is not SuperNode. Forwarding network list request to SuperNode at {super_host_http}:{super_port_http}")
        
        response = forward_request_to_super_node(
            endpoint="/network",
            method="GET"
        )
        return response.json(), response.status_code
    
    super_node = getattr(current_app, "super_node", None)
    if not super_node:
        logger.error("SuperNode instance not found in current_app.")
        return {}
    
    network_map = {}
    with super_node.peer_lock:
        super_addr = f"{super_node.host_http}:{super_node.port_http}"
        peer_addrs = []
        for peer_id, peer_info in super_node.peers.items():
            peer_addr = f"http: {peer_info['host_http']}:{peer_info['port_http']} | socket: {peer_info['addr_socket']}:{peer_info['port_socket']}"
            peer_addrs.append(peer_addr)
        network_map[super_addr] = peer_addrs

        # Add each peer and their connection to the super node
        for peer_id, peer_info in super_node.peers.items():
            addr = f"{peer_info['host_http']}:{peer_info['port_http']}"
            network_map[addr] = [super_addr]

    return network_map