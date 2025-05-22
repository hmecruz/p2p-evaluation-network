from config.env_loader import get_env_variable
from app.utils.validators import validate_ip, validate_port, validate_node_role

class Config:
    """Application + P2P node configuration."""

    # ——————————————————————————————————————
    # Flask Binding
    # ——————————————————————————————————————
    HOST: str = get_env_variable("HOST", "0.0.0.0")
    PORT: int = int(get_env_variable("PORT", "5000"))
    DEBUG: bool = get_env_variable("DEBUG", "False").lower() in ("1", "true", "yes")

    # ——————————————————————————————————————
    # P2P binding (separate port!)
    # ——————————————————————————————————————
    P2P_HOST: str = get_env_variable("P2P_HOST", HOST)
    P2P_PORT: int = int(get_env_variable("P2P_PORT", "6000"))

    # ——————————————————————————————————————
    # P2P Role & Peering
    # ——————————————————————————————————————
    NODE_ROLE: str = get_env_variable("NODE_ROLE", "peer")
    SUPER_PEER_HOST: str = get_env_variable("SUPER_PEER_HOST", "")
    SUPER_PEER_PORT: int = int(get_env_variable("SUPER_PEER_PORT", "0"))


    # ——————————————————————————————————————
    # Validation
    # ——————————————————————————————————————
    validate_node_role(NODE_ROLE)
    validate_ip(P2P_HOST)
    validate_port(P2P_PORT)
    if NODE_ROLE.lower() == "peer":
        validate_ip(SUPER_PEER_HOST)
        validate_port(SUPER_PEER_PORT)