from config.env_loader import get_env_variable

class Config:
    """
    Configuration class for the application.
    
    Attributes:
        DEBUG (bool): Debug mode flag.
        NODE_ROLE (str): Role of the node (peer or super_peer).
        PORT (int): Port number for the application.
        SUPER_PEER_ADDRESS (str): Address of the super peer.
    """

    PORT = int(get_env_variable("PORT", "7000"))
    HOST = get_env_variable("HOST", "localhost")