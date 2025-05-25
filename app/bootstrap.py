import os
import atexit

from config.logger import get_logger
from .nodes.node import Node
from .nodes.super_node import SuperNode
from .nodes.super_node_storage import SuperNodeStorage

logger = get_logger(__name__)

def init_p2p(app):
    """
    Initialize and start either a SuperNode or regular Node,
    and attach it to the Flask `app` context.
    """
    # Skip during the parent process startup by Werkzeug reloader
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return

    role = os.getenv("PEER_ROLE", "").lower()
    ip = os.getenv("PEER_HOST")
    port = int(os.getenv("PEER_PORT"))
    super_ip = os.getenv("SUPER_PEER_SOCKET_HOST")
    super_port = int(os.getenv("SUPER_PEER_SOCKET_PORT"))

    logger.info(f"Initializing node with role: {role}")

    if role == "super_peer":
        try:
            super_node = SuperNode(ip, port)
            app.super_node = super_node
            app.super_node_storage = SuperNodeStorage()
            super_node.start()
            logger.info(f"Super node started at {ip}:{port}")
        except OSError as e:
            logger.error(f"Failed to start SuperNode at {ip}:{port} — {e}")
            raise
    else: # role == "peer"
        try:
            node = Node(ip, port, super_ip, super_port)
            app.node = node
            app.node_storage = node.storage
            node.start()
            logger.info(f"Node started at {ip}:{port}")
        except OSError as e:
            logger.error(f"Failed to start Node at {ip}:{port} — {e}")
            raise

    # Register a clean shutdown when the Python process exits
    atexit.register(shutdown_node, app)

def shutdown_node(app):
    """
    Gracefully stop P2P nodes. Called at process exit.
    """
    node = getattr(app, 'node', None)
    if node:
        logger.info("Shutting down peer node...")
        node.leave_network()

    super_node = getattr(app, 'super_node', None)
    if super_node:
        logger.info("Shutting down super node...")
        super_node.stop()