import socket
import threading
from typing import Dict, Tuple

import requests 
from .protocol import Message, MessageType, P2PProtocol
from .node import Node
from config.logger import get_logger
from loadbalancer import LeastConnections
import os
import glob

logger = get_logger(__name__)

class SuperNode(Node):
    def __init__(self):
        # Initialize base Node (bind‑address from Config)
        super().__init__()

        # We are the super peer—ignore any SUPER_PEER_* env
        self.super_node_addr = None

        # Peer registry
        self.peers: Dict[str, Tuple[str,int]] = {}
        self.peer_lock = threading.Lock()

        # Override message handlers
        self.message_handlers = {
            MessageType.JOIN: self.handle_join,
            MessageType.LEAVE: self.handle_leave,
            MessageType.PING: self.handle_ping,
            MessageType.FAILOVER_NOTICE: self.handle_failover_notice,
        }
        self.lb = LeastConnections()
        self.lb.add_server((self.ip, self.port), 1)

    def log_prefix(self) -> str:
        return f"[SuperNode {self.id}, {self.ip}:{self.port}]"

    def start(self):
        """Bind, listen, and accept connections as the super peer."""
        try:
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) # Allow address reuse
            self.server_socket.bind((self.ip, self.port))
            self.server_socket.listen()
            self.running = True
            threading.Thread(target=self.accept_connections, daemon=True).start()
            logger.info(f"{self.log_prefix()} SuperNode started and listening.")
        except Exception as e:
            self.running = False
            logger.error(f"{self.log_prefix()} Failed to start SuperNode: {e}")

    def stop(self):
        """Gracefully shut down the super peer."""
        self.running = False
        try:
            self.server_socket.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        self.server_socket.close()
        logger.info(f"{self.log_prefix()} SuperNode shutdown complete.")

    # --- Message Handlers ---
    def handle_join(self, msg: Message, conn: socket.socket):
        try:
            peer_id = msg.sender_id
            ip = msg.payload["ip"]
            port = msg.payload["port"]
            with self.peer_lock:
                self.peers[peer_id] = (ip, port)
            logger.info(f"{self.log_prefix()} Peer {peer_id} joined from {ip}:{port}")
            self.lb.add_server((ip, port))
            ack = P2PProtocol.ack(self.id, True, "Welcome!")
            P2PProtocol.send_msg(conn, ack)

        except KeyError as e:
            logger.warning(f"{self.log_prefix()} JOIN payload missing field: {e}")
        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_join: {e}")

    def handle_leave(self, msg: Message, conn: socket.socket):
        try:
            peer_id = msg.sender_id
            with self.peer_lock:
                if peer_id in self.peers:
                    del self.peers[peer_id]
            logger.info(f"{self.log_prefix()} Peer {peer_id} has left the network")
            self.lb.remove_server((msg.payload["ip"], msg.payload["port"]))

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
            logger.info(f"{self.log_prefix()} Failover notice received: {msg.payload}")
            # You can trigger backup promotion logic here

        except Exception as e:
            logger.error(f"{self.log_prefix()} Error in handle_failover_notice: {e}")

    def distribute_projects_to_peers(self, project, evaluation_id):
        """Simulate load balancing of each project to peer nodes."""
        logger.info(f"Distributing the project under evaluation ID {evaluation_id}")

        try:
            assignments = []
            tests_path = os.path.join(project, "tests")
            if not os.path.isdir(tests_path):
                logger.warning(f"{self.log_prefix()} No 'tests' directory in {project}")
                raise FileNotFoundError(f"No 'tests' directory found in {project}")
            
            test_modules = glob.glob(os.path.join(tests_path, "*.py"))
            if not test_modules:
                logger.warning(f"{self.log_prefix()} No test modules found in {tests_path}")
                raise FileNotFoundError(f"No test modules found in {tests_path}")

            for test_module in test_modules:
                peer = self.lb.select_server()
                if not peer:
                    logger.error(f"{self.log_prefix()} No available peers to assign {test_module}")
                    continue

                logger.info(f"{self.log_prefix()} Assigning {test_module} to peer {peer}")
                assignments.append({
                    "test_module": test_module,
                    "peer": peer
                })

            self.send_to_peers(project, assignments, evaluation_id)

        except FileNotFoundError as e:
            logger.error(f"{self.log_prefix()} Error in distribute_projects_to_peers: {e}")
    
        
    
    def send_to_peers(self, project, assignments, evaluation_id):
        """Send the assignments to the selected peers."""
        logger.info(f"{self.log_prefix()} Sending assignments to peers for evaluation ID {evaluation_id}")

        peer_modules = {}
        for assignment in assignments:
            peer = assignment["peer"]
            test_module = assignment["test_module"]
            if peer not in peer_modules:
                peer_modules[peer] = []
            peer_modules[peer].append(test_module)

        for peer, modules in peer_modules.items():
            peer_ip, peer_port = peer
            url = f"http://{peer_ip}:{peer_port}/evaluation/modules"
            payload = {
                "projects": [project],
                "modules": modules
            }

            try:
                response = requests.post(url, json=payload)
                if response.status_code == 200:
                    logger.info(f"{self.log_prefix()} Successfully sent modules to {peer}")
                else:
                    logger.error(f"{self.log_prefix()} Failed to send modules to {peer}: {response.status_code} - {response.text}")
            except requests.RequestException as e:
                logger.error(f"{self.log_prefix()} Error sending modules to {peer}: {e}")


class BackupNode(Node):
    def __init__(self, ip: str, port: int, super_node_ip: str, super_node_port: int):
        super().__init__(ip, port, super_node_ip, super_node_port)
        self.is_backup = True

    def handle_message(self, msg: Message, conn: socket.socket):
        if msg.type == MessageType.FAILOVER_NOTICE:
            # Handle failover and become the super node
            logger.info(f"[BackupNode] Failover notice received: {msg.payload}")
            self.promote_to_super_peer()

    def promote_to_super_peer(self):
        """Logic to promote this node to super peer."""
        logger.info(f"[BackupNode] Promoting {self.id} to super peer.")
        # Perform tasks to promote this node, like reinitializing the super node structure
        # You can also send a message to other nodes about this promotion if needed.
        self.start()  # Start the backup node as the super peer
