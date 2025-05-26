# config/logger.py
import logging
import os
import threading

# Thread-local storage for node context
_context = threading.local()

def set_node_context(role: str, address: str, port: int):
    """Set the current thread's logging context."""
    _context.role = role.upper()
    _context.address = address
    _context.port = port

def get_node_context():
    """Get current thread's logging context for formatter."""
    role = getattr(_context, 'role', 'UNKNOWN')
    address = getattr(_context, 'address', '0.0.0.0')
    port = getattr(_context, 'port', None)
    return role, address, port

class ContextAwareFormatter(logging.Formatter):
    def format(self, record):
        role, address, port = get_node_context()
        port_str = f":{port}" if port else ""
        record.node_context = f"[{role}] {address}{port_str}"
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
