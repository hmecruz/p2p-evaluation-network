from typing import Optional
from config.env_loader import get_env_variable
from app.utils.validators import validate_ip, validate_port, validate_peer_role

class Config:
    """Application + P2P node configuration."""

    # ——————————————————————————————————————
    # Flask Binding -- HTTP Server
    # ——————————————————————————————————————
    HOST_HTTP: str = get_env_variable("HOST_HTTP", "0.0.0.0")
    PORT_HTTP: int = get_env_variable("PORT_HTTP", "5000", cast=int)
    DEBUG: bool = get_env_variable("DEBUG", "false", cast=lambda v: v.lower() in ("1","true"))

    # ——————————————————————————————————————
    # Peer Role & Addr & PORT -- Socket (!Different from Flask Binding)
    # ——————————————————————————————————————
    PEER_ROLE: str = get_env_variable("PEER_ROLE", required=True) # "super_peer" or "peer"
    PEER_ADDR_SOCKET: str = get_env_variable("PEER_ADDR_SOCKET", required=True)
    PEER_PORT_SOCKET: int = get_env_variable("PEER_PORT_SOCKET", required=True, cast=int)

    # ——————————————————————————————————————
    # P2P Role & Peering (Super Peer Flask HTTP)
    # ——————————————————————————————————————
    SUPER_PEER_HOST_HTTP: Optional[str] = get_env_variable("SUPER_PEER_HOST_HTTP")  # Super peer HTTP host (Flask)
    SUPER_PEER_PORT_HTTP: Optional[int] = get_env_variable("SUPER_PEER_PORT_HTTP", cast=int)  # Super peer HTTP port (Flask)

    # ——————————————————————————————————————
    # P2P Role & Peering (Super Peer Socket)
    # ——————————————————————————————————————
    SUPER_PEER_ADDR_SOCKET: Optional[str] = get_env_variable("SUPER_PEER_ADDR_SOCKET")  # Super peer socket address
    SUPER_PEER_PORT_SOCKET: Optional[int] = get_env_variable("SUPER_PEER_PORT_SOCKET", cast=int)  # Super peer socket port

    # ——————————————————————————————————————
    # Validation
    # ——————————————————————————————————————
    @classmethod
    def validate_all(cls):
        validate_peer_role(cls.PEER_ROLE)
        validate_ip(cls.PEER_ADDR_SOCKET)
        validate_port(cls.PEER_PORT_SOCKET)
        if cls.PEER_ROLE.lower() == "peer" and cls.SUPER_PEER_HOST_HTTP:
            validate_ip(cls.SUPER_PEER_HOST_HTTP)
            validate_port(cls.SUPER_PEER_PORT_HTTP)
            # Validate socket host and port only if set
            if cls.SUPER_PEER_ADDR_SOCKET:
                validate_ip(cls.SUPER_PEER_ADDR_SOCKET)
            if cls.SUPER_PEER_PORT_SOCKET:
                validate_port(cls.SUPER_PEER_PORT_SOCKET)