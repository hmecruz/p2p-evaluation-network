import socket
import threading
import uuid
import time
from config.logger import get_logger
from .node_storage import NodeStorage
from ..protocol.protocol import (
    P2PProtocol,
    Message,
    MessageType,
    ConnectionTimeoutError,
    MessageBadFormat,
)

logger = get_logger(__name__)


class Node:
    def __init__(self, ip: str, port: int, super_ip: str = None, super_port: int = None):
        self.id = str(uuid.uuid4())
        self.ip = ip
        self.port = port

        self.super_node_addr = (super_ip, super_port) if super_ip and super_port else None

        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.running = False

        self.client_socket = None
        self.connected_to_super = False
        self.storage = NodeStorage(f"{self.ip}:{self.port}")


        # Map of handlers for different message types
        self.message_handlers = {
            MessageType.ACK: self.handle_ack,
            MessageType.LEAVE: self.handle_leave,
        }

    def log_prefix(self) -> str:
        return f"[Node {self.id} | {self.ip}:{self.port}]"

    def start(self):
        """
        Bind & listen on the server socket, start accept loop, and
        optionally connect to the super node.
        """
        try:
            self.server_socket.bind((self.ip, self.port))
            self.server_socket.listen()
            self.running = True

            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info(f"{self.log_prefix()} Started listening.")

            if self.super_node_addr:
                self._connect_to_super_node()

        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Error during startup: {e}")
            raise

    def _accept_loop(self):
        """Accept incoming connections and spawn handler threads."""
        logger.info(f"{self.log_prefix()} Ready to accept connections.")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                logger.info(f"{self.log_prefix()} Accepted connection from {addr}")
                threading.Thread(target=self.handle_connection, args=(conn,), daemon=True).start()

            except OSError:
                if not self.running:
                    logger.info(f"{self.log_prefix()} Server socket closed, stopping accept loop.")
                    break
                logger.error(f"{self.log_prefix()} Error accepting connection")
                break

            except Exception as e:
                logger.error(f"{self.log_prefix()} Unexpected error in accept loop: {e}")
                break

    def handle_connection(self, conn: socket.socket):
        """Handle incoming socket communication."""
        with conn:
            while self.running:
                try:
                    msg = P2PProtocol.recv_msg(conn)
                    logger.info(f"{self.log_prefix()} Received message: {msg}")
                    handler = self.message_handlers.get(msg.type)
                    if handler:
                        handler(msg, conn)
                    else:
                        logger.warning(f"{self.log_prefix()} No handler for message type: {msg.type}")
                except (ConnectionTimeoutError, MessageBadFormat) as e:
                    logger.warning(f"{self.log_prefix()} Communication error: {e}")
                    break
                except Exception as e:
                    logger.error(f"{self.log_prefix()} Error handling message: {e}")
                    break

    def _connect_to_super_node(self):
        """Connect to super node and send JOIN message."""
        super_ip, super_port = self.super_node_addr
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect((super_ip, super_port))

            join_msg = P2PProtocol.join(self.id, self.ip, self.port)
            P2PProtocol.send_msg(self.client_socket, join_msg)
            logger.info(f"[Node {self.id} | {self.ip}:{self.port}] Sent JOIN to super node at {self.super_node_addr}")

            self.connected_to_super = True
            threading.Thread(target=self._send_heartbeat, daemon=True).start()
            logger.info(f"{self.log_prefix()} Connected to super node at {super_ip}:{super_port}")
            

        except Exception as e:
            self.connected_to_super = False
            logger.error(f"{self.log_prefix()} Failed to connect to super node: {e}")

    def _send_heartbeat(self):
        """Periodically send heartbeat messages to the super node."""
        while self.connected_to_super and self.running:
            try:
                heartbeat_msg = P2PProtocol.heartbeat(self.id, status="alive")
                P2PProtocol.send_msg(self.client_socket, heartbeat_msg)
                logger.debug(f"{self.log_prefix()} Sent heartbeat.")
            except Exception as e:
                logger.warning(f"{self.log_prefix()} Failed to send heartbeat: {e}")
                self.connected_to_super = False
                break  # Exit loop if heartbeats can’t be sent
            time.sleep(5)  # Interval between heartbeats

    def leave_network(self):
        """Notify super node and shutdown."""
        if self.client_socket:
            try:
                leave_msg = P2PProtocol.leave(self.id, "Node shutting down")
                P2PProtocol.send_msg(self.client_socket, leave_msg)
                try:
                    self.client_socket.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                self.client_socket.close()
            except Exception as e:
                logger.warning(f"{self.log_prefix()} Error sending leave message: {e}")

        self.running = False
        self.connected_to_super = False

        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()

        logger.info(f"{self.log_prefix()} Node shutdown complete.")

    # --- Message Handlers ---
    def handle_ack(self, msg: Message, conn: socket.socket):
        accepted = msg.payload.get("accepted")
        reason = msg.payload.get("reason")
        logger.info(f"{self.log_prefix()} ACK from {msg.sender_id} - Accepted: {accepted}, Reason: {reason}")

    def handle_leave(self, msg: Message, conn: socket.socket):
        reason = msg.payload.get("reason", "No reason given.")
        logger.info(f"{self.log_prefix()} Node {msg.sender_id} is leaving. Reason: {reason}")
