import logging
import os

def get_logger(name: str) -> logging.Logger:
    """Creates or retrieves a logger configured for the project."""
    log_level = "INFO".upper()  # You can change to DEBUG or WARNING as needed

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, log_level, logging.INFO))

    # Prevent log messages from propagating to the root logger
    logger.propagate = False

    if logger.hasHandlers():
        return logger

    # Create log directory if it doesn't exist
    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)

    # Handlers
    file_handler = logging.FileHandler(os.path.join(log_dir, 'app.log'), mode='w')
    console_handler = logging.StreamHandler()

    # Format
    formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(name)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
