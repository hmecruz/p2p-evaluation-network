import socket
import threading
from typing import Dict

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
    def __init__(
        self,
        host_http: str,
        port_http: int,
        addr_socket: str,
        port_socket: int
    ):
        super().__init__(
            host_http=host_http,
            port_http=port_http,
            addr_socket=addr_socket,
            port_socket=port_socket,
            super_host_http=None,
            super_port_http=None,
            super_addr_socket=None,
            super_port_socket=None
        )

        self.aggregation_storage = AggregationStorage()

        # Connected peers: peer_id -> {http and socket info}
        # {
        #     "peer_id": {
        #         "host_http": "peer_host",
        #         "port_http": 8080,
        #         "addr_socket": "peer_socket_address",
        #         "port_socket": 12345
        #     }
        # }
        self.peers: Dict[str, dict] = {}
        self.peer_lock = threading.Lock()

        self.load_balancer = LeastConnections()
        self.load_balancer.add_server((self.host_http, self.port_http), start_value=1)

        self.message_handlers.update({
            MessageType.JOIN: self.handle_join,
            MessageType.LEAVE: self.handle_leave,
            MessageType.HEARTBEAT: self.handle_heartbeat,
        })

    def start(self):
        try:
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.addr_socket, self.port_socket))
            self.server_socket.listen()
            self.running = True

            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info("Listening for incoming connections.")

        except Exception as e:
            self.running = False
            logger.error(f"Error during startup: {e}")
            raise

    def stop(self):
        self.running = False
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()
        logger.info("Shutdown complete.")

    def handle_join(self, msg: Message, conn: socket.socket):
        peer_id = msg.sender_id
        host_http = msg.payload.get("host_http")
        port_http = msg.payload.get("port_http")
        addr_socket = msg.payload.get("addr_socket")
        port_socket = msg.payload.get("port_socket")

        if not all([addr_socket, port_socket, host_http, port_http]):
            logger.warning(f"Invalid JOIN payload: {msg.payload}")
            return

        with self.peer_lock:
            self.peers[peer_id] = {
                "host_http": host_http,
                "port_http": port_http,
                "addr_socket": addr_socket,
                "port_socket": port_socket,
            }
            self.load_balancer.add_server((host_http, port_http))
            logger.info(f"Peer {peer_id} joined at HTTP={host_http}:{port_http}, SOCKET={addr_socket}:{port_socket}")

        ack = P2PProtocol.ack(self.id, accepted=True, reason="Join successful")
        P2PProtocol.send_msg(conn, ack)

    def handle_leave(self, msg: Message, conn: socket.socket):
        peer_id = msg.sender_id
        reason = msg.payload.get("reason", "No reason provided")

        with self.peer_lock:
            peer_info = self.peers.pop(peer_id, None)
            if peer_info:
                host_http = peer_info["host_http"]
                port_http = peer_info["port_http"]
                addr_socket = peer_info["addr_socket"]
                port_socket = peer_info["port_socket"]
                self.load_balancer.remove_server((host_http, port_http))
                logger.info(f"Peer {peer_id} HTTP = {host_http}:{port_http} | SOCKET {addr_socket}:{port_socket} - left network. Reason: {reason}")
            else:
                logger.info(f"Leave received from unknown peer {peer_id}")

        ack = P2PProtocol.ack(self.id, accepted=True, reason="Leave acknowledged")
        P2PProtocol.send_msg(conn, ack)

    def handle_heartbeat(self, msg: Message, conn: socket.socket):
        logger.debug(f"Received heartbeat from {msg.sender_id}")
