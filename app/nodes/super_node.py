import socket
import threading
import os
import glob
import requests

from typing import Dict, Tuple
from ..protocol.protocol import (
    Message,
    MessageType,
    P2PProtocol,
    JoinMessage,
    FailoverNoticeMessage,
    MessageBadFormat,
    InvalidPayloadError,
    ConnectionClosedError,
)
from .node import Node
from .load_balancer import LeastConnections
from config.logger import get_logger
from flask import current_app

logger = get_logger(__name__)

class SuperNode(Node):
    def __init__(self, ip: str, port: int):
        super().__init__(ip, port, super_ip=None, super_port=None)

        self.super_node_addr = None

        # Track peers: peer_id -> (ip, port)
        self.peers: Dict[str, Tuple[str, int]] = {}
        self.peer_lock = threading.Lock()

        # Load balancer: choose the peer with least active connections
        self.load_balancer = LeastConnections()
        self.load_balancer.add_server((self.ip, self.port), start_value=1)

        # Override the message handlers for JOIN / LEAVE / PING / FAILOVER
        self.message_handlers = {
            MessageType.JOIN:               self.handle_join,
            MessageType.LEAVE:              self.handle_leave,
            MessageType.PING:               self.handle_ping,
            MessageType.FAILOVER_NOTICE:    self.handle_failover_notice,
            MessageType.EVALUATION_RESULT: self.handle_evaluation_result,
        }

    def log_prefix(self) -> str:
        return f"[SuperNode {self.id} | {self.ip}:{self.port}]"

    def start(self):
        """
        Bind & listen with SO_REUSEADDR set, then start the accept loop.
        """
        try:
            # Allow quick restart
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.ip, self.port))
            self.server_socket.listen()
            self.running = True

            # Launch the accept loop from Node
            threading.Thread(target=self._accept_loop, daemon=True).start()
            logger.info(f"{self.log_prefix()} SuperNode started and listening.")
        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Failed to start SuperNode: {e}")
            raise

    def stop(self):
        """
        Gracefully shut down the SuperNode server socket.
        """
        self.running = False
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()
        logger.info(f"{self.log_prefix()} SuperNode shutdown complete.")

    # --- JOIN / LEAVE / PING / FAILOVER Handlers ---

    def handle_join(self, msg: Message, conn: socket.socket):
        try:
            join_msg = JoinMessage(msg.sender_id,
                                   msg.payload["ip"],
                                   msg.payload["port"])
            peer_id = join_msg.sender_id
            ip, port = join_msg.payload["ip"], join_msg.payload["port"]

            with self.peer_lock:
                self.peers[peer_id] = (ip, port)
                self.load_balancer.add_server((ip, port))

            logger.info(f"{self.log_prefix()} Peer {peer_id} joined at {ip}:{port}")
            logger.debug(f"{self.log_prefix()} Current peers: {self.peers}")

            ack = P2PProtocol.ack(self.id, True, "Welcome!")
            P2PProtocol.send_msg(conn, ack)

        except KeyError as e:
            logger.warning(f"{self.log_prefix()} JOIN missing field: {e}")
        except InvalidPayloadError as e:
            logger.warning(f"{self.log_prefix()} JOIN invalid payload: {e}")
        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_join: {e}")

    def handle_leave(self, msg: Message, conn: socket.socket):
        try:
            peer_id = msg.sender_id
            with self.peer_lock:
                if peer_id in self.peers:
                    ip, port = self.peers.pop(peer_id)
                    self.load_balancer.remove_server((ip, port))

            logger.info(f"{self.log_prefix()} Peer {peer_id} left")
            logger.debug(f"{self.log_prefix()} Current peers: {self.peers}")

            # Close the connection with that peer
            conn.close()

        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_leave: {e}")

    def handle_ping(self, msg: Message, conn: socket.socket):
        try:
            pong = P2PProtocol.pong(self.id)
            P2PProtocol.send_msg(conn, pong)
            logger.debug(f"{self.log_prefix()} Responded with PONG to {msg.sender_id}")
        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_ping: {e}")

    def handle_failover_notice(self, msg: Message, conn: socket.socket):
        try:
            notice = FailoverNoticeMessage(msg.sender_id,
                                           msg.payload["failed_peer_id"])
            failed_id = notice.payload["failed_peer_id"]
            logger.info(f"{self.log_prefix()} Failover notice: peer {failed_id} failed")
            # TODO: reassign tasks or promote backups here
        except KeyError as e:
            logger.warning(f"{self.log_prefix()} FAILOVER_NOTICE missing field: {e}")
        except InvalidPayloadError as e:
            logger.warning(f"{self.log_prefix()} FAILOVER_NOTICE invalid: {e}")
        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_failover_notice: {e}")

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
        