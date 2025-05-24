from typing import Optional
from config.env_loader import get_env_variable
from app.utils.validators import validate_ip, validate_port, validate_peer_role

class Config:
    """Application + P2P node configuration."""

    # ——————————————————————————————————————
    # Flask Binding
    # ——————————————————————————————————————
    HOST: str = get_env_variable("HOST", "0.0.0.0")
    PORT: int = get_env_variable("PORT", "5000", cast=int)
    DEBUG: bool = get_env_variable("DEBUG", "false", cast=lambda v: v.lower() in ("1","true"))

    # ——————————————————————————————————————
    # Peer Role & Addr & PORT (!Different from Flask Binding)
    # ——————————————————————————————————————
    PEER_ROLE: str = get_env_variable("PEER_ROLE", required=True) # "super_peer" or "peer"
    PEER_HOST: str = get_env_variable("PEER_HOST", required=True)
    PEER_PORT: int = get_env_variable("PEER_PORT", required=True, cast=int)

    # ——————————————————————————————————————
    # P2P Role & Peering
    # ——————————————————————————————————————
    SUPER_PEER_HOST: Optional[str] = get_env_variable("SUPER_PEER_HOST")
    SUPER_PEER_PORT: Optional[int] = get_env_variable("SUPER_PEER_PORT", cast=int)

    # ——————————————————————————————————————
    # Validation
    # ——————————————————————————————————————
    @classmethod
    def validate_all(cls):
        validate_peer_role(cls.PEER_ROLE)
        validate_ip(cls.PEER_HOST)
        validate_port(cls.PEER_PORT)
        if cls.PEER_ROLE.lower() == "peer" and cls.SUPER_PEER_HOST:
            validate_ip(cls.SUPER_PEER_HOST)
            validate_port(cls.SUPER_PEER_PORT)