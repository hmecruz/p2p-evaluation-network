import time
import socket
import threading
from typing import Dict, Optional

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

        self.aggregation_storage = AggregationStorage(self)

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
            MessageType.EVALUATION_RESULT: self.handle_evaluation_result,
            MessageType.HEARTBEAT: self.handle_heartbeat,
            MessageType.EVAL_RESULT: self.handle_evaluation_result,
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
        try:
            with self.peer_lock:
                peer_info = self.peers.pop(peer_id, None)
                if peer_info:
                    self.load_balancer.remove_server((peer_info["addr_socket"], peer_info["port_socket"]))
                    logger.info(f"Peer {peer_id} left. Reason: {reason}")
                else:
                    logger.info(f"Leave received from unknown peer {peer_id}")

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
            if msg.type == MessageType.EVAL_RESULT:
                payload = msg.payload
                evaluation_id = payload["evaluation_id"]
                partial_result = payload["partial_result"]
                project_name = partial_result["project_name"]
                pass_count = partial_result["pass_count"]
                fail_count = partial_result["fail_count"]
                module_results = partial_result["module_results"]
                test_counts = partial_result["test_counts"]

                logger.info(
                f"Received EVAL_RESULT for evaluation_id={evaluation_id}, project={project_name}, "
                f"modules={[m['module_name'] for m in module_results]}"
                )

                for module in module_results:
                    module_name = module["module_name"]
                    mod_pass = module.get("pass_count", 0)
                    mod_fail = module.get("fail_count", 0)

                    self.aggregation_storage.add_module_result(
                        evaluation_id=evaluation_id,
                        project_name=project_name,
                        module_name=module_name,
                        pass_count=mod_pass,
                        fail_count=mod_fail,
                    )
                    logger.debug(
                    f"Added module result: evaluation_id={evaluation_id}, module={module_name}, "
                    f"pass_count={pass_count}, fail_count={fail_count}"
                    )
                
                self.aggregation_storage.update_test_counts(
                    evaluation_id=evaluation_id,
                    executed=test_counts["executed"],
                    running=test_counts["running"],
                    pending=test_counts["pending"]
                )

                agg = self.aggregation_storage.get_report(evaluation_id)
                logger.info(f"Current aggregation for {evaluation_id}: {agg}")

                logger.info(f"Aggregated EVAL_RESULT for {project_name} in evaluation {evaluation_id} (pass={pass_count}, fail={fail_count})")
                with self.peer_lock:
                    peer_info = self.peers.get(msg.sender_id)
                    if peer_info:
                        self.load_balancer.update((peer_info["host_http"], peer_info["port_http"]))
                        logger.info(f"Updated load balancer for peer {msg.sender_id}")
                    else:
                        logger.warning(f"Could not update load balancer: peer {msg.sender_id} not found")
            elif msg.type == MessageType.EVALUATION_RESULT:
                # Optionally handle legacy or per-module results here
                logger.warning("Received EVALUATION_RESULT message, but aggregation expects EVAL_RESULT format.")

            else:
                logger.warning(f"Unknown message type for evaluation result: {msg.type}")

        except Exception as e:
            logger.error(f"Error in handle_evaluation_result: {e}")
        
    def handle_heartbeat(self, msg: Message, conn: socket.socket):
        logger.debug(f"Received heartbeat from {msg.sender_id}")
