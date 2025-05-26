import os
import atexit

from config.logger import get_logger, set_node_context
from .nodes.node import Node
from .nodes.super_node import SuperNode

logger = get_logger(__name__)

def init_p2p(app):
    """
    Initialize and start either a SuperNode or regular Node, and attach it to the Flask `app` context.
    """

    # Skip during the parent process startup by Werkzeug reloader
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return

    # Load configuration values
    role          = app.config.get("PEER_ROLE", "").lower()
    socket_addr   = app.config['PEER_HOST_SOCKET']
    socket_port   = app.config['PEER_PORT_SOCKET']
    http_host     = app.config['HOST_HTTP']
    http_port     = app.config['PORT_HTTP']
    super_address = app.config['SUPER_PEER_HOST_SOCKET']
    super_port    = app.config['SUPER_PEER_PORT_SOCKET']

    # Set the node context for enriched logging
    set_node_context(
        role=role,
        host_http=http_host,
        port_http=http_port,
        address_socket=socket_addr,
        port_socket=socket_port
    )

    logger.info(f"Initializing node with role: {role}")

    if role == "super_peer":
        try:
            super_node = SuperNode(socket_addr, socket_port)
            super_node.start()
            app.super_node = super_node
            logger.info(f"Started and listening")
        except OSError as e:
            logger.error(f"Failed to start — {e}")
            raise
    else:  # role = "peer"
        try:
            node = Node(socket_addr, socket_port, super_address, super_port)
            node.start()
            app.node = node
            logger.info(f"Started and listening")
        except OSError as e:
            logger.error(f"Failed to start — {e}")
            raise

    # Register a clean shutdown when the Python process exits
    atexit.register(shutdown_node, app)

def shutdown_node(app):
    """
    Gracefully stop P2P nodes. Called at process exit.
    """
    node = getattr(app, 'node', None)
    if node:
        logger.info("Shutting down...")
        node.leave_network()

    super_node = getattr(app, 'super_node', None)
    if super_node:
        logger.info("Shutting down...")
        super_node.stop()
