import socket
import threading
from typing import Dict, Tuple

from .node import Node
from .aggregation_storage import AggregationStorage
from .load_balancer import LeastConnections
from config.logger import get_logger
from ..protocol.protocol import (
    P2PProtocol,
    Message,
    MessageType,
)

logger = get_logger(__name__)

class SuperNode(Node):
    def __init__(self, address: str, port: int):
        super().__init__(address=address, port=port, super_address=None, super_port=None)
        
        # Initialize storage
        self.aggregation_storage = AggregationStorage()

        # Track connected peers: peer_id -> (address, port)
        self.peers: Dict[str, Tuple[str, int]] = {}
        self.peer_lock = threading.Lock()

        # Load balancer (e.g., for job distribution)
        self.load_balancer = LeastConnections()
        self.load_balancer.add_server((self.address, self.port), start_value=1)

        # Extend base class handler map
        self.message_handlers.update({
            MessageType.JOIN: self.handle_join,
            MessageType.LEAVE: self.handle_leave,
            MessageType.HEARTBEAT: self.handle_heartbeat,
        })

    def start(self):
        """
        Start SuperNode server with socket options and listening.
        """
        try:
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.address, self.port))
            self.server_socket.listen()
            self.running = True

            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info("Listening for incoming connections.")

        except Exception as e:
            self.running = False
            logger.error(f"Error during startup: {e}")
            raise

    def stop(self):
        """
        Stop the SuperNode server.
        """
        self.running = False
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()
        logger.info("Shutdown complete.")

    # --- Message Handlers ---
    def handle_join(self, msg: Message, conn: socket.socket):
        """
        Handle a JOIN message from a peer.
        """
        peer_id = msg.sender_id
        address = msg.payload.get("address")
        port = msg.payload.get("port")

        if not address or not port:
            logger.warning(f"Invalid JOIN payload: {msg.payload}")
            return

        with self.peer_lock:
            self.peers[peer_id] = (address, port)
            self.load_balancer.add_server((address, port))
            logger.info(f"Peer {peer_id} joined at {address}:{port}")

        ack = P2PProtocol.ack(self.id, accepted=True, reason="Join successful")
        P2PProtocol.send_msg(conn, ack)

    def handle_leave(self, msg: Message, conn: socket.socket):
        """
        Handle a LEAVE message from a peer.
        """
        peer_id = msg.sender_id
        reason = msg.payload.get("reason", "No reason provided")

        with self.peer_lock:
            peer = self.peers.pop(peer_id, None)
            if peer:
                self.load_balancer.remove_server(peer)
                logger.info(f"Peer {peer_id} left. Reason: {reason}")
            else:
                logger.info(f"Leave received from unknown peer {peer_id}")

        ack = P2PProtocol.ack(self.id, accepted=True, reason="Leave acknowledged")
        P2PProtocol.send_msg(conn, ack)

    def handle_heartbeat(self, msg: Message, conn: socket.socket):
        logger.debug(f"Received heartbeat from {msg.sender_id}")
