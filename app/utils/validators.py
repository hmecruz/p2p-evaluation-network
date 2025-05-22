def validate_node_role(role: str, valid_roles=None):
    if valid_roles is None:
        valid_roles = {"super_peer", "peer"}
    if role.lower() not in valid_roles:
        raise ValueError(f"Invalid NODE_ROLE: '{role}'. Must be one of {valid_roles}.")

def validate_ip(ip: str):
    # Very basic IP format check, can be improved or replaced by libraries like `ipaddress`
    if ip == "localhost":
        return
    
    parts = ip.split('.')
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise ValueError(f"Invalid IP address: '{ip}'.")

def validate_port(port: int):
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port number: '{port}'. Must be between 1 and 65535.")