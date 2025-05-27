import requests

from config.config import Config
from config.logger import get_logger

logger = get_logger(__name__)

def forward_request_to_super_node(
    endpoint: str,
    method: str = "GET",
    params: dict = None,
    headers: dict = None,
    json: dict = None,
    files: dict = None,
    data: dict = None,
) -> requests.Response:
    """Generic HTTP request forwarder to the SuperNode."""
    url = f"http://{Config.SUPER_PEER_HOST_HTTP}:{Config.SUPER_PEER_PORT_HTTP}{endpoint}"
    logger.info(f"Forwarding {method.upper()} request to SuperNode: {url}")

    try:
        response = requests.request(
            method=method.upper(),
            url=url,
            headers=headers,
            params=params,
            json=json,
            files=files,
            data=data,
            timeout=10,
        )
        return response
    except requests.RequestException as e:
        logger.error(f"Failed to contact SuperNode: {e}")
        error_response = requests.models.Response()
        error_response.status_code = 502
        error_response._content = b'{"error": "Failed to contact SuperNode"}'
        return error_response