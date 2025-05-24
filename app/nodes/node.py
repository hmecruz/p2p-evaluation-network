import socket
import threading
import uuid
import time
from app.nodes.node_storage import NodeStorage
from ..protocol.protocol import Message, MessageType, P2PProtocol
from config.logger import get_logger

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

        # Message handlers by MessageType
        self.message_handlers = {
            MessageType.ACK: self.handle_ack,
            MessageType.PING: self.handle_ping,
            MessageType.PONG: self.handle_pong,
            MessageType.FAILOVER_NOTICE: self.handle_failover_notice,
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

            # Start the accept‐loop thread
            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info(f"{self.log_prefix()} Started listening.")

            # If configured, connect to super node as a client
            if self.super_node_addr:
                self._connect_to_super_node()

        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Error during startup: {e}")
            raise

    def _accept_loop(self):
        """
        Internal loop that accepts incoming connections and
        hands each off to handle_connection().
        """
        logger.info(f"{self.log_prefix()} Ready to accept connections.")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                logger.info(f"{self.log_prefix()} Accepted connection from {addr}")
                threading.Thread(
                    target=self.handle_connection, args=(conn,), daemon=True
                ).start()

            except OSError:
                # If we've been asked to stop, exit quietly
                if not self.running:
                    logger.info(f"{self.log_prefix()} Server socket closed, stopping accept loop.")
                    break
                # Otherwise unexpected socket error
                logger.error(f"{self.log_prefix()} Error accepting connection")
                break

            except Exception as e:
                logger.error(f"{self.log_prefix()} Unexpected error in accept loop: {e}")
                break

    def handle_connection(self, conn: socket.socket):
        """
        Shared connection handler: reads messages and dispatches
        to the appropriate handler in message_handlers.
        """
        with conn:
            while self.running:
                try:
                    msg = P2PProtocol.recv_msg(conn)
                    handler = self.message_handlers.get(msg.type)
                    if handler:
                        handler(msg, conn)
                    else:
                        logger.warning(f"{self.log_prefix()} No handler for message type: {msg.type}")
                except Exception as e:
                    logger.error(f"{self.log_prefix()} Error handling message: {e}")
                    break

    def _connect_to_super_node(self):
        """
        Open a client socket to the super node and start heartbeats.
        """
        super_ip, super_port = self.super_node_addr
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect((super_ip, super_port))

            join_msg = P2PProtocol.join(self.id, self.ip, self.port)
            P2PProtocol.send_msg(self.client_socket, join_msg)

            self.connected_to_super = True
            threading.Thread(target=self._send_heartbeat, daemon=True).start()
            logger.info(f"{self.log_prefix()} Connected to super node at {super_ip}:{super_port}")

        except Exception as e:
            self.connected_to_super = False
            logger.error(f"{self.log_prefix()} Failed to connect to super node: {e}")

    def _send_heartbeat(self):
        """
        Periodically ping the super node to indicate liveness.
        """
        while self.running and self.connected_to_super:
            try:
                ping = Message(type=MessageType.PING, sender_id=self.id)
                P2PProtocol.send_msg(self.client_socket, ping)
                time.sleep(5)
            except Exception as e:
                logger.error(f"{self.log_prefix()} Heartbeat failed: {e}")
                self.connected_to_super = False
                break

    def leave_network(self):
        """
        Gracefully disconnect from the super node and stop
        accepting new connections.
        """
        # First, notify super node if we have a client socket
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

        # Stop the accept loop
        self.running = False
        self.connected_to_super = False

        # Close the server socket
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()

        logger.info(f"{self.log_prefix()} Node shutdown complete.")

    # --- Default message handlers ---

    def handle_ack(self, msg: Message, conn: socket.socket):
        logger.info(f"{self.log_prefix()} ACK received: {msg.payload.get('msg')}")

    def handle_ping(self, msg: Message, conn: socket.socket):
        pong = Message(type=MessageType.PONG, sender_id=self.id)
        P2PProtocol.send_msg(conn, pong)
        logger.debug(f"{self.log_prefix()} Responded with PONG")

    def handle_pong(self, msg: Message, conn: socket.socket):
        logger.debug(f"{self.log_prefix()} PONG received from {msg.sender_id}")

    def handle_failover_notice(self, msg: Message, conn: socket.socket):
        logger.info(f"{self.log_prefix()} Failover notice received: {msg.payload}")
