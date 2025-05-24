import json
import time
from enum import Enum
from dataclasses import dataclass, asdict, field
from typing import Any, Dict, Optional
from socket import socket

from config.logger import get_logger

logger = get_logger(__name__)


# --- Enums ---
class MessageType(str, Enum):
    JOIN = "JOIN"
    ACK = "ACK"
    LOOKUP = "LOOKUP"                 # Request peer location by ID
    LOOKUP_RESULT = "LOOKUP_RESULT"   # Respond with peer IP/port
    PING = "PING"
    PONG = "PONG"
    FAILOVER_NOTICE = "FAILOVER_NOTICE"
    LEAVE = "LEAVE"
    ROLE_CHANGE = "ROLE_CHANGE"
    EVALUATION_RESULT = "EVALUATION_RESULT"


# --- Base Message ---
@dataclass
class Message:
    type: MessageType
    sender_id: str
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=lambda: time.time())

    def __repr__(self):
        return (
            f"Message(type={self.type}, sender_id={self.sender_id}, "
            f"payload={self.payload}, timestamp={self.timestamp})"
        )

    def to_json(self) -> str:
        """Serialize the message to JSON with its fields."""
        return json.dumps(asdict(self))

    @staticmethod
    def from_json(json_str: str) -> "Message":
        """
        Deserialize JSON into a Message.
        Raises:
          - InvalidMessageType if `type` is not in MessageType
          - MessageBadFormat for any parsing errors
        """
        try:
            data = json.loads(json_str)
            try:
                msg_type = MessageType(data["type"])
            except ValueError:
                raise InvalidMessageType(data.get("type", "UNKNOWN"))

            return Message(
                type=msg_type,
                sender_id=data["sender_id"],
                payload=data.get("payload", {}),
                timestamp=data.get("timestamp", None),
            )
        except (KeyError, TypeError, json.JSONDecodeError) as e:
            raise MessageBadFormat(f"Invalid message structure: {e}")


# --- Message subclasses with validation ---
class JoinMessage(Message):
    def __init__(self, sender_id: str, ip: str, port: int):
        if not ip or not isinstance(port, int):
            raise InvalidPayloadError("JoinMessage requires a valid IP and integer port.")
        super().__init__(MessageType.JOIN, sender_id, {"ip": ip, "port": port})


class AckMessage(Message):
    def __init__(self, sender_id: str, accepted: bool, reason: Optional[str] = None):
        if not isinstance(accepted, bool):
            raise InvalidPayloadError("AckMessage requires a boolean 'accepted' value.")
        super().__init__(MessageType.ACK, sender_id, {"accepted": accepted, "reason": reason})


class LookupMessage(Message):
    def __init__(self, sender_id: str, target_id: str):
        """
        LookupMessage asks the super peer: "Where is peer with ID=target_id?"
        """
        if not target_id:
            raise InvalidPayloadError("LookupMessage requires a 'target_id'.")
        super().__init__(MessageType.LOOKUP, sender_id, {"target_id": target_id})


class LookupResultMessage(Message):
    def __init__(self, sender_id: str, target_id: str, ip: str, port: int):
        """
        LookupResultMessage responds with the located peer's address.
        """
        if not target_id or not ip or not isinstance(port, int):
            raise InvalidPayloadError(
                "LookupResultMessage requires target_id, ip, and int port."
            )
        super().__init__(
            MessageType.LOOKUP_RESULT,
            sender_id,
            {"target_id": target_id, "ip": ip, "port": port},
        )


class PingMessage(Message):
    def __init__(self, sender_id: str, uptime: Optional[float] = None):
        if uptime is not None and not isinstance(uptime, (int, float)):
            raise InvalidPayloadError("PingMessage uptime must be numeric.")
        payload = {"uptime": uptime} if uptime is not None else {}
        super().__init__(MessageType.PING, sender_id, payload)


class PongMessage(Message):
    def __init__(self, sender_id: str):
        super().__init__(MessageType.PONG, sender_id)


class FailoverNoticeMessage(Message):
    def __init__(self, sender_id: str, failed_peer_id: str):
        if not failed_peer_id:
            raise InvalidPayloadError("FailoverNoticeMessage requires 'failed_peer_id'.")
        super().__init__(
            MessageType.FAILOVER_NOTICE, sender_id, {"failed_peer_id": failed_peer_id}
        )


class LeaveMessage(Message):
    def __init__(self, sender_id: str, reason: Optional[str] = None):
        super().__init__(MessageType.LEAVE, sender_id, {"reason": reason})


class RoleChangeMessage(Message):
    def __init__(self, sender_id: str, new_role: str):
        if new_role not in {"super", "backup", "regular"}:
            raise InvalidPayloadError(f"Invalid role: {new_role}")
        super().__init__(MessageType.ROLE_CHANGE, sender_id, {"new_role": new_role})

class EvaluationResultMessage(Message):
    def __init__(self, sender_id: str, evaluation_id: str, project_name: str, raw_reports: list, modules: list):
        payload = {
            "evaluation_id": evaluation_id,
            "project_name": project_name,
            "raw_reports": raw_reports,
            "modules": modules
        }
        super().__init__(MessageType.EVALUATION_RESULT, sender_id, payload)


# --- Protocol handler ---
class P2PProtocol:
    @staticmethod
    def _recv_exact(conn: socket, n: int, timeout: float = 10.0) -> bytes:
        """
        Receive exactly `n` bytes from the connection or raise on timeout.

        Args:
            conn: socket connection
            n: number of bytes to receive
            timeout: timeout in seconds for receiving the full data

        Returns:
            bytes received

        Raises:
            ConnectionClosedError if connection closed prematurely
            TimeoutError if timeout exceeded
        """
        data = b""
        conn.settimeout(timeout)
        try:
            while len(data) < n:
                packet = conn.recv(n - len(data))
                if not packet:
                    raise ConnectionClosedError()
                data += packet
        except socket.timeout:
            raise TimeoutError(f"Timeout after {timeout}s waiting for {n} bytes")
        finally:
            conn.settimeout(None)  # Reset timeout to blocking mode
        return data

    @classmethod
    def send_msg(cls, connection: socket, msg: Message):
        """Frame and send a Message over a socket."""
        try:
            json_data = msg.to_json().encode("utf-8")
            length = len(json_data).to_bytes(2, "big")
            connection.sendall(length + json_data)
        except Exception as e:
            logger.error(f"Failed to send message: {e}")

    @classmethod
    def recv_msg(cls, connection: socket) -> Message:
        """Receive and parse a Message from a socket."""
        try:
            length_bytes = cls._recv_exact(connection, 2)
            length = int.from_bytes(length_bytes, byteorder="big")
            json_data = cls._recv_exact(connection, length).decode("utf-8")
            base_msg = Message.from_json(json_data)
            logger.debug(f"Received message: {base_msg}")
            return base_msg
        except Exception as e:
            raise MessageBadFormat(f"Error receiving message: {e}")

    # Factory methods
    @classmethod
    def join(cls, sender_id: str, ip: str, port: int) -> JoinMessage:
        return JoinMessage(sender_id, ip, port)

    @classmethod
    def ack(cls, sender_id: str, accepted: bool, reason: Optional[str] = None) -> AckMessage:
        return AckMessage(sender_id, accepted, reason)

    @classmethod
    def peer_not_found(cls, sender_id: str, target_id: str) -> AckMessage:
        """Helper for super peer: peer lookup failed."""
        return AckMessage(sender_id, False, f"Peer '{target_id}' not found")

    @classmethod
    def lookup(cls, sender_id: str, target_id: str) -> LookupMessage:
        return LookupMessage(sender_id, target_id)

    @classmethod
    def lookup_result(
        cls, sender_id: str, target_id: str, ip: str, port: int
    ) -> LookupResultMessage:
        return LookupResultMessage(sender_id, target_id, ip, port)

    @classmethod
    def ping(cls, sender_id: str, uptime: Optional[float] = None) -> PingMessage:
        return PingMessage(sender_id, uptime)

    @classmethod
    def pong(cls, sender_id: str) -> PongMessage:
        return PongMessage(sender_id)

    @classmethod
    def failover_notice(cls, sender_id: str, failed_peer_id: str) -> FailoverNoticeMessage:
        return FailoverNoticeMessage(sender_id, failed_peer_id)

    @classmethod
    def leave(cls, sender_id: str, reason: Optional[str] = None) -> LeaveMessage:
        return LeaveMessage(sender_id, reason)

    @classmethod
    def role_change(cls, sender_id: str, new_role: str) -> RoleChangeMessage:
        return RoleChangeMessage(sender_id, new_role)
    
    @classmethod
    def evaluation_result(
        cls, sender_id: str, evaluation_id: str, project_name: str, raw_reports: list, modules: list
    ) -> EvaluationResultMessage:
        return EvaluationResultMessage(sender_id, evaluation_id, project_name, raw_reports, modules)


# --- Custom exceptions ---
class MessageBadFormat(Exception):
    def __init__(self, message: str):
        super().__init__(message)


class InvalidMessageType(Exception):
    def __init__(self, msg_type: str):
        super().__init__(f"Invalid message type: {msg_type}")


class ConnectionClosedError(Exception):
    def __init__(self):
        super().__init__("Connection was closed unexpectedly.")


class PeerNotFoundError(Exception):
    def __init__(self, peer_id: str):
        super().__init__(f"Peer with ID '{peer_id}' not found in the network.")


class InvalidPayloadError(Exception):
    def __init__(self, message: str):
        super().__init__(f"Invalid payload: {message}")
