from flask import current_app
from config.config import Config
from .node import Node
from .super_node import SuperNode
from config.logger import get_logger

logger = get_logger(__name__)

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

def init_p2p(app):
    """
    Initialize and start either a SuperNode or regular Node,
    and attach it to the Flask `app` context.
    """
    role = Config.NODE_ROLE.lower()
    logger.info(f"Initializing node with role: {role}")

    if role == "super_peer":
        sp = SuperNode()
        sp.start()
        app.super_node = sp
    else:
        n = Node()
        n.start()
        app.node = n

    app.teardown_appcontext(shutdown_node)