from flask import current_app
from config.logger import get_logger
from .nodes.node import Node
from .nodes.super_node import SuperNode

logger = get_logger(__name__)

def init_p2p(app):
    """
    Initialize and start either a SuperNode or regular Node,
    and attach it to the Flask `app` context.
    """
    role = app.config.get("PEER_ROLE", "").lower()
    ip = app.config['PEER_HOST']
    port = app.config['PEER_PORT']
    super_ip = app.config['SUPER_PEER_HOST']
    super_port = app.config['SUPER_PEER_PORT']

    logger.info(f"Initializing node with role: {role}")

    if role == "super_peer":
        super_node = SuperNode(ip, port)
        super_node.start()
        app.super_node = super_node
        logger.info(f"Super node started at {ip}:{port}")
    else: # role == "peer"
        node = Node(ip, port, super_ip, super_port)
        node.start()
        app.node = node
        logger.info(f"Node started at {ip}:{port}")

    app.teardown_appcontext(shutdown_node)

def shutdown_node(exception=None):
    """
    Called on Flask app teardown to gracefully stop P2P nodes.
    """
    node = getattr(current_app, 'node', None)
    if node:
        logger.info("Shutting down peer node...")
        node.leave_network()

    super_node = getattr(current_app, 'super_node', None)
    if super_node:
        logger.info("Shutting down super node...")
        super_node.stop()
