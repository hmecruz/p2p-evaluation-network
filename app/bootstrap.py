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
    role              = app.config.get("PEER_ROLE", "").lower()
    host_http         = app.config['HOST_HTTP']
    port_http         = app.config['PORT_HTTP']
    addr_socket       = app.config['PEER_ADDR_SOCKET']
    port_socket       = app.config['PEER_PORT_SOCKET']
    super_host_http   = app.config.get('SUPER_PEER_HOST_HTTP')
    super_port_http   = app.config.get('SUPER_PEER_PORT_HTTP')
    super_addr_socket = app.config['SUPER_PEER_ADDR_SOCKET']
    super_port_socket = app.config['SUPER_PEER_PORT_SOCKET']

    # Set the node context for enriched logging
    set_node_context(
        role=role,
        host_http=host_http,
        port_http=port_http,
        addr_socket=addr_socket,
        port_socket=port_socket,
    )

    logger.info(f"Initializing node with role: {role}")

    if role == "super_peer":
        try:
            super_node = SuperNode(
                host_http=host_http,
                port_http=port_http,
                addr_socket=addr_socket,
                port_socket=port_socket
            )
            super_node.start()
            app.super_node = super_node
            logger.info(f"Started and listening")
        except OSError as e:
            logger.error(f"Failed to start — {e}")
            raise
    else:  # role = "peer"
        try:
            node = Node(
                host_http=host_http,
                port_http=port_http,
                addr_socket=addr_socket,
                port_socket=port_socket,
                super_host_http=super_host_http,
                super_port_http=super_port_http,
                super_addr_socket=super_addr_socket,
                super_port_socket=super_port_socket
            )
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
