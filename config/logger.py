# config/logger.py
import logging
import os
import threading

# Thread-local storage for node context
_context = threading.local()

def set_node_context(role: str, host_http: str, port_http: int, address_socket: str, port_socket: int):
    """Set the current thread's logging context."""
    _context.role = role.upper()
    _context.host_http = host_http
    _context.port_http = port_http
    _context.address_socket = address_socket
    _context.port_socket = port_socket

def get_node_context():
    """Get current thread's logging context for formatter."""
    role = getattr(_context, 'role', 'UNKNOWN')
    host_http = getattr(_context, 'host_http', '0.0.0.0')
    port_http = getattr(_context, 'port_http', '5000')
    address_socket = getattr(_context, 'address_socket', '0.0.0.0')
    port_socket = getattr(_context, 'port_socket', '0')

    # Build a unified context string
    return f"[{role}] HTTP={host_http}:{port_http} | SOCKET={address_socket}:{port_socket}"

class ContextAwareFormatter(logging.Formatter):
    def format(self, record):
        record.node_context = get_node_context()
        return super().format(record)

def get_logger(name: str) -> logging.Logger:
    log_level = "INFO".upper()

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, log_level, logging.INFO))
    logger.propagate = False

    if logger.hasHandlers():
        return logger

    os.makedirs("logs", exist_ok=True)
    file_handler = logging.FileHandler("logs/app.log", mode='w')
    console_handler = logging.StreamHandler()

    formatter = ContextAwareFormatter(
        '%(asctime)s - %(levelname)s - %(node_context)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
