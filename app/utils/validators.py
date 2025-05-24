def validate_peer_role(role: str, valid_roles=None):
    if valid_roles is None:
        valid_roles = {"super_peer", "peer"}
    if role.lower() not in valid_roles:
        raise ValueError(f"Invalid NODE_ROLE: '{role}'. Must be one of {valid_roles}.")

import re

def validate_ip(ip: str):
    if ip == "localhost":
        return
    # Accept valid IPv4
    parts = ip.split('.')
    if len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return
    # Accept simple hostname regex (letters, digits, dashes, no spaces)
    hostname_regex = re.compile(r"^[a-zA-Z0-9\-]+$")
    if hostname_regex.match(ip):
        return
    #raise ValueError(f"Invalid IP address or hostname: '{ip}'.")

def validate_port(port: int):
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port number: '{port}'. Must be between 1 and 65535.")