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
    TimeRequestMessage,
    TimeResponseMessage
)

logger = get_logger(__name__)


class Node:
    def __init__(
        self,
        host_http: str,
        port_http: int,
        addr_socket: str,
        port_socket: int,
        super_host_http: str = None,
        super_port_http: int = None,
        super_addr_socket: str = None,
        super_port_socket: int = None
    ):
        self.id = str(uuid.uuid4())

        # Local node's HTTP binding info
        self.host_http = host_http
        self.port_http = port_http

        # Local node's socket binding info
        self.addr_socket = addr_socket
        self.port_socket = port_socket

        # Super node's HTTP binding info
        self.super_host_http = super_host_http
        self.super_port_http = super_port_http

        # Super node's socket binding info
        self.super_addr_socket = super_addr_socket
        self.super_port_socket = super_port_socket

        # Create tuple for socket connection to super node (if provided)
        self.super_node_addr = (
            (self.super_addr_socket, self.super_port_socket)
            if self.super_addr_socket and self.super_port_socket
            else None
        )


        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.running = False

        self.client_socket = None
        self.connected_to_super = False
        self.storage = NodeStorage()


        # Message type handlers
        self.message_handlers = {
            MessageType.ACK: self.handle_ack,
            MessageType.LEAVE: self.handle_leave,
            MessageType.TIME_REQUEST: self.handle_time_request,
        }

    def start(self):
        """
        Bind & listen on the server socket, start accept loop, and
        optionally connect to the super node.
        """
        try:
            # Use socket binding info here
            self.server_socket.bind((self.addr_socket, self.port_socket))
            self.server_socket.listen()
            self.running = True

            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info("Listening for incoming connections.")

            if self.super_node_addr:
                self._connect_to_super_node()

        except Exception as e:
            logger.error(f"Error during startup: {e}")
            self.running = False
            raise

    def _accept_loop(self):
        """Accept incoming connections and spawn handler threads."""
        logger.info("Ready to accept connections.")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                logger.info(f"Accepted connection from {addr}.")
                threading.Thread(target=self.handle_connection, args=(conn,), daemon=True).start()

            except OSError:
                if not self.running:
                    logger.info("Server socket closed, stopping accept loop.")
                    break
                logger.error("Error accepting connection.")
                break

            except Exception as e:
                logger.error(f"Unexpected error in accept loop: {e}")
                break

    def handle_connection(self, conn: socket.socket):
        """Handle incoming socket communication."""
        with conn:
            while self.running:
                try:
                    msg = P2PProtocol.recv_msg(conn)
                    handler = self.message_handlers.get(msg.type)
                    if handler:
                        handler(msg, conn)
                    else:
                        logger.warning(f"No handler for message type: {msg.type}")
                except (ConnectionTimeoutError, MessageBadFormat) as e:
                    logger.warning(f"Communication error: {e}")
                    break
                except Exception as e:
                    logger.error(f"Error handling message: {e}")
                    break

    def _connect_to_super_node(self):
        """Connect to super node and send JOIN message."""
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect(self.super_node_addr)

            join_msg = P2PProtocol.join(
                sender_id=self.id,
                host_http=self.host_http,
                port_http=self.port_http,
                addr_socket=self.addr_socket,
                port_socket=self.port_socket,
            )
            P2PProtocol.send_msg(self.client_socket, join_msg)
            logger.info(f"[Node {self.id} | HTTP={self.host_http}:{self.port_http}, SOCKET={self.addr_socket}:{self.port_socket}] Sent JOIN to super node at {self.super_node_addr}")

            self.connected_to_super = True
            threading.Thread(target=self._send_heartbeat, daemon=True).start()
            logger.info(f"Connected to super node at {self.super_addr_socket}:{self.super_port_socket}.")

        except Exception as e:
            self.connected_to_super = False
            logger.error(f"Failed to connect to super node: {e}")

    def _send_heartbeat(self):
        """Periodically send heartbeat messages to the super node."""
        while self.connected_to_super and self.running:
            try:
                heartbeat_msg = P2PProtocol.heartbeat(self.id, status="alive")
                P2PProtocol.send_msg(self.client_socket, heartbeat_msg)
                logger.debug("Sent heartbeat.")
            except Exception as e:
                logger.warning(f"Failed to send heartbeat: {e}")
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
                logger.warning(f"Error sending leave message: {e}")

        self.running = False
        self.connected_to_super = False

        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()

        logger.info("Node shutdown complete.")

    # --- Message Handlers ---
    def handle_ack(self, msg: Message, conn: socket.socket):
        accepted = msg.payload.get("accepted")
        reason = msg.payload.get("reason")
        logger.info(f"ACK from {msg.sender_id} - Accepted: {accepted}, Reason: {reason}")

    def handle_leave(self, msg: Message, conn: socket.socket):
        reason = msg.payload.get("reason", "No reason given.")
        logger.info(f"Node {msg.sender_id} is leaving. Reason: {reason}")

    def handle_time_request(self, msg: Message, conn: socket.socket):
        evaluation_id = msg.payload.get("evaluation_id")
        start, end = self.storage.get_evaluation_time(evaluation_id)
        resp = P2PProtocol.time_response(self.id, evaluation_id, start, end)
        P2PProtocol.send_msg(conn, resp)
        return