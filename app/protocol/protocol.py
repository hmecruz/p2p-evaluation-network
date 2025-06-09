import json
import time
import traceback
from enum import Enum
from dataclasses import dataclass, asdict, field
from typing import Any, Dict, Optional
from socket import socket, timeout as SocketTimeout

from config.logger import get_logger

logger = get_logger(__name__)


# --- Enums ---
class MessageType(str, Enum):
    JOIN = "JOIN"
    ACK = "ACK"
    LEAVE = "LEAVE"
    EVALUATION_RESULT = "EVALUATION_RESULT"
    HEARTBEAT = "HEARTBEAT"
    EVAL_RESULT = "EVAL_RESULT"
    TIME_REQUEST = "TIME_REQUEST"
    TIME_RESPONSE = "TIME_RESPONSE"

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

            if "type" not in data or "sender_id" not in data:
                raise MessageBadFormat("Missing required fields: 'type' and 'sender_id'")

            if not isinstance(data["sender_id"], str):
                raise MessageBadFormat("Field 'sender_id' must be a string")

            try:
                msg_type = MessageType(data["type"])
            except ValueError:
                raise InvalidMessageType(data.get("type", "UNKNOWN"))

            if msg_type == MessageType.TIME_RESPONSE:
                return TimeResponseMessage(
                    data["sender_id"],
                    data["payload"]["evaluation_id"],
                    data["payload"].get("start"),
                    data["payload"].get("end"),
                )
            if msg_type == MessageType.TIME_REQUEST:
                return TimeRequestMessage(
                    data["sender_id"],
                    data["payload"]["evaluation_id"],
                )

            # Fallback to base Message
            return Message(
                type=msg_type,
                sender_id=data["sender_id"],
                payload=data.get("payload", {}),
                timestamp=data.get("timestamp", time.time()),
            )
        except (KeyError, TypeError, json.JSONDecodeError) as e:
            raise MessageBadFormat(f"Invalid message structure: {e}")


# --- Message subclasses with validation ---
class JoinMessage(Message):
    def __init__(self, sender_id: str, host_http: str, port_http: int, addr_socket: str, port_socket: int):
        if not (host_http and isinstance(port_http, int) and addr_socket and isinstance(port_socket, int)):
            raise InvalidPayloadError("JoinMessage requires host_http, port_http(int), addr_socket, port_socket(int).")
        payload = {
            "host_http": host_http,
            "port_http": port_http,
            "addr_socket": addr_socket,
            "port_socket": port_socket,
        }
        super().__init__(MessageType.JOIN, sender_id, payload)

class AckMessage(Message):
    def __init__(self, sender_id: str, accepted: bool, reason: Optional[str] = None):
        if not isinstance(accepted, bool):
            raise InvalidPayloadError("AckMessage requires a boolean 'accepted' value.")
        super().__init__(MessageType.ACK, sender_id, {"accepted": accepted, "reason": reason})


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

class HeartbeatMessage(Message):
    def __init__(self, sender_id: str, status: str = "alive"):
        if status not in {"alive", "idle", "busy"}:
            raise InvalidPayloadError("HeartbeatMessage requires a valid status (alive, idle, busy).")
        super().__init__(MessageType.HEARTBEAT, sender_id, {"status": status})

class EvalResultMessage(Message):
    def __init__(self, sender_id: str, evaluation_id: str, partial_result: dict):
        """
        partial_result should follow this structure:
        {
            "project_name": str,
            "pass_count": int,
            "fail_count": int,
            "module_results": [
                {"module_name": str, "pass_percentage": float, "fail_percentage": float},
                ...
            ],
            "test_counts": {"executed": int, "running": int, "pending": int}
        }
        """
        if not isinstance(partial_result, dict):
            raise InvalidPayloadError("EvalResultMessage requires a dict partial_result")

        required_keys = {"project_name", "pass_count", "fail_count", "module_results", "test_counts"}
        if not required_keys.issubset(partial_result.keys()):
            missing = required_keys - partial_result.keys()
            raise InvalidPayloadError(f"Missing keys in partial_result: {missing}")

        # Validate that each module result has 'module_name', 'pass_percentage', 'fail_percentage'
        for module_result in partial_result.get("module_results", []):
            if not all(k in module_result for k in ("module_name", "pass_percentage", "fail_percentage")):
                raise InvalidPayloadError("Each module_result must contain 'module_name', 'pass_percentage', and 'fail_percentage'")

            # Optionally validate that pass_percentage and fail_percentage are floats between 0 and 100
            for key in ("pass_percentage", "fail_percentage"):
                val = module_result[key]
                if not (isinstance(val, (int, float)) and 0 <= val <= 100):
                    raise InvalidPayloadError(f"{key} must be a float between 0 and 100")

        # Validate types of test_counts keys
        test_counts = partial_result.get("test_counts", {})
        if not all(k in test_counts for k in ("executed", "running", "pending")):
            raise InvalidPayloadError("test_counts must contain executed, running, and pending")

        payload = {
            "evaluation_id": evaluation_id,
            "partial_result": partial_result,
        }
        super().__init__(MessageType.EVAL_RESULT, sender_id, payload)


class TimeRequestMessage(Message):
    def __init__(self, sender_id: str, evaluation_id: str):
        super().__init__(MessageType.TIME_REQUEST, sender_id, {"evaluation_id": evaluation_id})


class TimeResponseMessage(Message):
    def __init__(self, sender_id: str, evaluation_id: str, start: float, end: float):
        super().__init__(MessageType.TIME_RESPONSE, sender_id, {"evaluation_id": evaluation_id, "start": start, "end": end})
             

# --- Protocol handler ---
class P2PProtocol:
    MAX_MESSAGE_SIZE = 100 * 1024 * 1024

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
            ConnectionTimeoutError if timeout exceeded
        """
        data = b""
        conn.settimeout(timeout)
        try:
            while len(data) < n:
                packet = conn.recv(n - len(data))
                if not packet:
                    raise ConnectionClosedError()
                data += packet
        except SocketTimeout:
            raise ConnectionTimeoutError(f"Timeout after {timeout}s waiting for {n} bytes")
        finally:
            conn.settimeout(None)  # Reset timeout to blocking mode
        return data

    @classmethod
    def send_msg(cls, connection: socket, msg: Message):
        """Frame and send a Message over a socket."""
        try:
            json_data = msg.to_json().encode("utf-8")
            length = len(json_data).to_bytes(4, "big")
            connection.sendall(length + json_data)
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            logger.debug(traceback.format_exc())
            raise

    @classmethod
    def recv_msg(cls, connection: socket) -> Message:
        """Receive and parse a Message from a socket."""
        try:
            length_bytes = cls._recv_exact(connection, 4)
            length = int.from_bytes(length_bytes, byteorder="big")
            if length > cls.MAX_MESSAGE_SIZE:
                raise MessageBadFormat(f"Message too large: {length} bytes")

            json_data = cls._recv_exact(connection, length).decode("utf-8")
            base_msg = Message.from_json(json_data)
            logger.debug(f"Received message: {base_msg}")
            return base_msg
        except Exception as e:
            logger.error(f"recv_msg error: {e}")
            logger.debug(traceback.format_exc())
            raise MessageBadFormat(f"Error receiving message: {e}")

    # Factory methods
    @classmethod
    def join(cls, sender_id: str, host_http: str, port_http: int, addr_socket: str, port_socket: int) -> JoinMessage:
        return JoinMessage(sender_id, host_http, port_http, addr_socket, port_socket)

    @classmethod
    def ack(cls, sender_id: str, accepted: bool, reason: Optional[str] = None) -> AckMessage:
        return AckMessage(sender_id, accepted, reason)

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

    @classmethod
    def heartbeat(cls, sender_id: str, status: str = "alive") -> HeartbeatMessage:
        return HeartbeatMessage(sender_id, status)
    
    @classmethod
    def eval_result(cls, sender_id: str, evaluation_id: str, partial_result: dict) -> EvalResultMessage:
        return EvalResultMessage(sender_id, evaluation_id, partial_result)

    @classmethod
    def time_request(cls, sender_id: str, evaluation_id: str) -> TimeRequestMessage:
        return TimeRequestMessage(sender_id, evaluation_id)

    @classmethod
    def time_response(cls, sender_id: str, evaluation_id: str, start: float, end: float) -> TimeResponseMessage:
        return TimeResponseMessage(sender_id, evaluation_id, start, end)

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


class ConnectionTimeoutError(Exception):
    def __init__(self, message: str):
        super().__init__(message)


class PeerNotFoundError(Exception):
    def __init__(self, peer_id: str):
        super().__init__(f"Peer with ID '{peer_id}' not found in the network.")


class InvalidPayloadError(Exception):
    def __init__(self, message: str):
        super().__init__(f"Invalid payload: {message}")
