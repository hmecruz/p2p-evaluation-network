from config.env_loader import get_env_variable

class Config:
    """Application + P2P node configuration."""

    # ——————————————————————————————————————
    # Flask Binding
    # ——————————————————————————————————————
    HOST = get_env_variable("HOST", "0.0.0.0")
    PORT = int(get_env_variable("PORT", "5000"))
    DEBUG = get_env_variable("DEBUG", "False").lower() in ("1","true","yes")

    # ——————————————————————————————————————
    # P2P binding (separate port!)
    # ——————————————————————————————————————
    P2P_HOST = get_env_variable("P2P_HOST", HOST)
    P2P_PORT = int(get_env_variable("P2P_PORT", "6000"))

    # ——————————————————————————————————————
    # P2P Role & Peering
    # ——————————————————————————————————————
    NODE_ROLE = get_env_variable("NODE_ROLE", "peer")      # "peer" or "super_peer"
    SUPER_PEER_HOST = get_env_variable("SUPER_PEER_HOST", "")
    SUPER_PEER_PORT = int(get_env_variable("SUPER_PEER_PORT", "0"))