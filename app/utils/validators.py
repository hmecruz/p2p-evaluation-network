import re

def validate_peer_role(role: str, valid_roles=None):
    """Ensure the node role is one of the allowed roles."""
    if valid_roles is None:
        valid_roles = {"super_peer", "peer"}
    if role.lower() not in valid_roles:
        raise ValueError(f"Invalid NODE_ROLE: '{role}'. Must be one of {valid_roles}.")

def validate_ip(ip: str):
    """Validate a string is a proper IP address or hostname."""
    if ip == "localhost":
        return
    # IPv4 check
    parts = ip.split('.')
    if len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return
    # Hostname check
    if re.fullmatch(r"[a-zA-Z0-9\-]+", ip):
        return
    #raise ValueError(f"Invalid IP address or hostname: '{ip}'.")

def validate_port(port: int):
    """Validate a port is within the valid range."""
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port number: '{port}'. Must be between 1 and 65535.")