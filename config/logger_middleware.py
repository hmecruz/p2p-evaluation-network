from config.logger import set_node_context
from config.config import Config

def logging_context_middleware(app):
    @app.before_request
    def set_context_for_http_request():
        set_node_context(
            role=Config.PEER_ROLE,
            host_http=Config.HOST_HTTP,
            port_http=Config.PORT_HTTP,
            address_socket=Config.PEER_HOST_SOCKET,
            port_socket=Config.PEER_PORT_SOCKET,
        )