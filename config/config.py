from config.env_loader import get_env_variable
from app.utils.validators import validate_ip, validate_port, validate_peer_role

class Config:
    """Application + P2P node configuration."""

    # ——————————————————————————————————————
    # Flask Binding
    # ——————————————————————————————————————
    HOST: str = get_env_variable("HOST", "0.0.0.0")
    PORT: int = int(get_env_variable("PORT", "5000"))
    DEBUG: bool = get_env_variable("DEBUG", "False").lower() in ("1", "true", "yes")

    # ——————————————————————————————————————
    # Peer Role & Addr & PORT (!Different from Flask Binding)
    # ——————————————————————————————————————
    PEER_ROLE: str = get_env_variable("PEER_ROLE")
    PEER_HOST: str = get_env_variable("PEER_HOST") 
    PEER_PORT: int = int(get_env_variable("PEER_PORT"))

    # ——————————————————————————————————————
    # P2P Role & Peering
    # ——————————————————————————————————————
    SUPER_PEER_HOST: str = get_env_variable("SUPER_PEER_HOST") or None
    SUPER_PEER_PORT: int = int(get_env_variable("SUPER_PEER_PORT")) or None

    # ——————————————————————————————————————
    # Validation
    # ——————————————————————————————————————
    validate_peer_role(PEER_ROLE)
    validate_ip(PEER_HOST)
    validate_port(PEER_PORT)
    if PEER_ROLE.lower() == "peer":
        validate_ip(SUPER_PEER_HOST) if SUPER_PEER_HOST else None
        validate_port(SUPER_PEER_PORT) if SUPER_PEER_PORT else None