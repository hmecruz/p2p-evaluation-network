import socket
import threading
from typing import Dict, Tuple

from .node import Node
from .load_balancer import LeastConnections
from config.logger import get_logger
from flask import current_app
from ..protocol.protocol import (
    P2PProtocol,
    Message,
    MessageType,
)

logger = get_logger(__name__)


class SuperNode(Node):
    def __init__(self, ip: str, port: int):
        super().__init__(ip, port, super_ip=None, super_port=None)

        self.super_node_addr = None

        # Track connected peers: peer_id -> (ip, port)
        self.peers: Dict[str, Tuple[str, int]] = {}
        self.peer_lock = threading.Lock()

        # Load balancer (e.g., for job distribution)
        self.load_balancer = LeastConnections()
        self.load_balancer.add_server((self.ip, self.port), start_value=1)

        # Extend base class handler map
        self.message_handlers.update({
            MessageType.JOIN: self.handle_join,
            MessageType.LEAVE: self.handle_leave,
            MessageType.EVALUATION_RESULT: self.handle_evaluation_result,
            MessageType.HEARTBEAT: self.handle_heartbeat,
        })

    def log_prefix(self) -> str:
        return f"[SuperNode {self.id} | {self.ip}:{self.port}]"

    def start(self):
        """
        Start SuperNode server with socket options and listening.
        """
        try:
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.ip, self.port))
            self.server_socket.listen()
            self.running = True

            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info(f"{self.log_prefix()} SuperNode started and listening.")

        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Failed to start SuperNode: {e}")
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
        logger.info(f"{self.log_prefix()} SuperNode shutdown complete.")

    # --- Message Handlers ---
    def handle_join(self, msg: Message, conn: socket.socket):
        """
        Handle a JOIN message from a peer.
        """
        peer_id = msg.sender_id
        ip = msg.payload.get("ip")
        port = msg.payload.get("port")

        if not ip or not port:
            logger.warning(f"{self.log_prefix()} Invalid JOIN payload: {msg.payload}")
            return

        with self.peer_lock:
            self.peers[peer_id] = (ip, port)
            self.load_balancer.add_server((ip, port))
            logger.info(f"{self.log_prefix()} Peer {peer_id} joined at {ip}:{port}")
            logger.info(f"Current peers: {self.peers}")
            logger.info(f"Load balancer servers: {self.load_balancer.servers}")

        ack = P2PProtocol.ack(self.id, accepted=True, reason="Join successful")
        P2PProtocol.send_msg(conn, ack)

    def handle_leave(self, msg: Message, conn: socket.socket):
        """
        Handle a LEAVE message from a peer.
        """
        peer_id = msg.sender_id
        reason = msg.payload.get("reason", "No reason provided")

        try:
            with self.peer_lock:
                peer = self.peers.pop(peer_id, None)
                if peer:
                    self.load_balancer.remove_server(peer)
                    logger.info(f"{self.log_prefix()} Peer {peer_id} left. Reason: {reason}")
                else:
                    logger.info(f"{self.log_prefix()} Leave received from unknown peer {peer_id}")

            ack = P2PProtocol.ack(self.id, accepted=True, reason="Leave acknowledged")
            P2PProtocol.send_msg(conn, ack)

        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_leave: {e}")

    def handle_ping(self, msg: Message, conn: socket.socket):
        try:
            pong = P2PProtocol.pong(self.id)
            P2PProtocol.send_msg(conn, pong)
            logger.debug(f"{self.log_prefix()} Responded with PONG to {msg.sender_id}")
        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_ping: {e}")



    def handle_evaluation_result(self, msg: Message, conn: socket.socket):
        try:
            payload = msg.payload
            evaluation_id = payload["evaluation_id"]
            project_name = payload["project_name"]
            module_name = payload["module_name"]
            passed = payload["passed"]
            failed = payload["failed"]

            # Access the SuperNodeStorage instance
            storage = getattr(current_app, "super_node_storage", None)
            if storage is None:
                logger.error(f"{self.log_prefix()} No super_node_storage found in app context.")
                return

            # Ensure the evaluation is started
            if not storage.get_evaluation(evaluation_id):
                storage.start_evaluation(evaluation_id, project_name)

            # Store the module result
            storage.complete_module(evaluation_id, module_name, passed, failed)
            logger.info(f"{self.log_prefix()} Stored results for {module_name} in evaluation {evaluation_id} (passed={passed}, failed={failed})")

            ack = P2PProtocol.ack(self.id, True, f"Results for {module_name} received.")
            P2PProtocol.send_msg(conn, ack)

        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_evaluation_result: {e}")
        
    def handle_heartbeat(self, msg: Message, conn: socket.socket):
        logger.debug(f"{self.log_prefix()} Received heartbeat from {msg.sender_id}")