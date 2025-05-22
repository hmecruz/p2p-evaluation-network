import socket
from ..endpoints.networking.protocol import (
    Message, MessageType, 
)
from .node import Node
from config.logger import get_logger

logger = get_logger(__name__)

class BackupNode(Node):
    def __init__(self):
        super().__init__()
        self.is_backup = True

    def handle_message(self, msg: Message, conn: socket.socket):
        if msg.type == MessageType.FAILOVER_NOTICE:
            logger.info(f"[BackupNode] Failover notice received: {msg.payload}")
            self.promote_to_super_peer()
        else:
            super().handle_message(msg, conn)

    def promote_to_super_peer(self):
        """Promote this backup node to become the new super peer."""
        logger.info(f"[BackupNode] Promoting {self.id} to super peer.")
        from .super_node import SuperNode
        new_super = SuperNode()
        new_super.start()
        logger.info(f"[BackupNode] Super peer promotion complete.")
