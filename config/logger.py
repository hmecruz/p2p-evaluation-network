import logging

def get_logger(name: str) -> logging.Logger:
    """Creates or retrieves a logger configured for the project."""
    # Define a static log level
    log_level = "INFO".upper()  # Static log level, can change to "DEBUG", "WARNING", etc.

    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, log_level, logging.INFO))  # Default to INFO if invalid level

    if not logger.handlers:
        # Create handlers if not already set
        file_handler = logging.FileHandler('logs/app.log', mode='w')
        console_handler = logging.StreamHandler()

        # Define log format
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(name)s - %(message)s'
        )

        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    return logger
