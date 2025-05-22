import socket
import threading
import uuid
import time
from ..endpoints.networking.protocol import Message, MessageType, P2PProtocol
from config.config import Config
from config.logger import get_logger

logger = get_logger(__name__)

class Node:
    def __init__(self):
        # Unique ID for this node
        self.id = str(uuid.uuid4())

        # Use config values directly
        self.ip = Config.P2P_HOST
        self.port = Config.P2P_PORT

        # If configured as a peer, set super node address from config
        if Config.NODE_ROLE.lower() == "peer" and Config.SUPER_PEER_HOST and Config.SUPER_PEER_PORT:
            self.super_node_addr = (Config.SUPER_PEER_HOST, Config.SUPER_PEER_PORT)
        else:
            self.super_node_addr = None

        # Socket setup
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client_socket = None  # Outgoing connection socket to super node
        self.running = False
        self.connected_to_super = False

        # Message handlers map
        self.message_handlers = {
            MessageType.ACK: self.handle_ack,
            MessageType.PING: self.handle_ping,
            MessageType.PONG: self.handle_pong,
            MessageType.FAILOVER_NOTICE: self.handle_failover_notice,
        }

    def log_prefix(self) -> str:
        return f"[Node {self.id}, {self.ip}:{self.port}]"

    def start(self):
        try:
            self.server_socket.bind((self.ip, self.port))
            self.server_socket.listen()
            self.running = True
            threading.Thread(target=self.accept_connections, daemon=True).start()
            logger.info(f"{self.log_prefix()} Started and listening.")

            # Connect to super node if configured
            if self.super_node_addr:
                self.connect_to_super_node(*self.super_node_addr)

        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Error during startup: {e}")

    def connect_to_super_node(self, super_ip: str, super_port: int):
        self.super_node_addr = (super_ip, super_port)
        try:
            self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.client_socket.connect(self.super_node_addr)
            msg = P2PProtocol.join(self.id, self.ip, self.port)
            P2PProtocol.send_msg(self.client_socket, msg)
            self.connected_to_super = True
            threading.Thread(target=self.send_heartbeat, daemon=True).start()
            logger.info(f"{self.log_prefix()} Connected to super node at {super_ip}:{super_port}")
        except Exception as e:
            self.connected_to_super = False
            logger.error(f"{self.log_prefix()} Failed to connect to super node {super_ip}:{super_port}: {e}")

    def accept_connections(self):
        logger.info(f"{self.log_prefix()} Ready to accept connections.")
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
                logger.info(f"{self.log_prefix()} Accepted connection from {addr[0]}:{addr[1]}")
                threading.Thread(target=self.handle_connection, args=(conn,), daemon=True).start()
            except OSError:
                logger.info(f"{self.log_prefix()} Server socket closed.")
                break
            except Exception as e:
                logger.error(f"{self.log_prefix()} Error accepting connection: {e}")

    def handle_connection(self, conn: socket.socket):
        with conn:
            while self.running:
                try:
                    msg = P2PProtocol.recv_msg(conn)
                    self.handle_message(msg, conn)
                except Exception as e:
                    logger.error(f"{self.log_prefix()} Error handling message: {e}")
                    break

    def send_heartbeat(self):
        while self.running and self.connected_to_super:
            try:
                if self.client_socket:
                    ping = Message(type=MessageType.PING, sender_id=self.id)
                    P2PProtocol.send_msg(self.client_socket, ping)
                    time.sleep(5)
                else:
                    logger.warning(f"{self.log_prefix()} No client socket available for heartbeat.")
                    break
            except Exception as e:
                logger.error(f"{self.log_prefix()} Heartbeat failed: {e}")
                self.connected_to_super = False
                break

    def leave_network(self):
        if self.client_socket:
            try:
                leave_msg = P2PProtocol.leave(self.id, "Node shutting down")
                P2PProtocol.send_msg(self.client_socket, leave_msg)
                try:
                    self.client_socket.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass  # Ignore shutdown errors
                self.client_socket.close()
            except Exception as e:
                logger.warning(f"{self.log_prefix()} Error sending leave message: {e}")
        self.running = False
        self.connected_to_super = False
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass  # Ignore shutdown errors
        self.server_socket.close()
        logger.info(f"{self.log_prefix()} Node shutdown complete.")

    def handle_message(self, msg: Message, conn: socket.socket):
        logger.info(f"{self.log_prefix()} Received message of type {msg.type}")
        handler = self.message_handlers.get(msg.type)
        if handler:
            handler(msg, conn)
        else:
            logger.warning(f"{self.log_prefix()} No handler for message type: {msg.type}")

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
