"""
logging_setup.py

Configures logging for the application with consistent formatting and output options.
"""

import logging
from pathlib import Path
from typing import Optional

from .utils import PROJECT_DIR

# Default log file in the root directory
DEFAULT_LOG_FILE = PROJECT_DIR / "scraper.log"

class SearchTermFilter(logging.Filter):
    """
    Filter that adds search term to log records.
    This allows associating log messages with specific search terms.
    """
    def __init__(self, name: str = '', search_term: str = 'N/A'):
        super().__init__(name)
        self.search_term = search_term
        
    def filter(self, record):
        record.search_term = self.search_term
        return True

class CustomFormatter(logging.Formatter):
    """
    Custom formatter that handles missing search_term attribute.
    """
    def format(self, record):
        if not hasattr(record, 'search_term'):
            record.search_term = 'N/A'
        return super().format(record)

def setup_logger(name: str = __name__, log_level: int = logging.DEBUG, 
                 log_file: Optional[Path] = DEFAULT_LOG_FILE,
                 console: bool = False):
    """
    Configure and return a logger with consistent settings.
    
    Args:
        name: Logger name (usually __name__ from the calling module)
        log_level: Logging level for the logger
        log_file: Optional path to a log file
        console: If True, log to console as well (default is False)
        
    Returns:
        logging.Logger: Configured logger instance
    """
    # Get or create logger
    logger = logging.getLogger(name)
    
    # Only configure if it hasn't been configured yet
    if not logger.handlers:
        logger.propagate = False
        logger.setLevel(log_level)
        
        # Create formatter
        formatter = CustomFormatter('%(asctime)s - %(levelname)s - %(search_term)s - %(module)s - %(funcName)s - %(message)s')
        
        # Add file handler if specified
        if log_file:
            # Ensure directory exists
            log_file.parent.mkdir(parents=True, exist_ok=True)
            
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(formatter)
            file_handler.setLevel(log_level)
            logger.addHandler(file_handler)
        
        if console:
            # Add console handler
            console_handler = logging.StreamHandler()
            console_handler.setFormatter(formatter)
            console_handler.setLevel(logging.ERROR)  # Only ERROR and above to console
            logger.addHandler(console_handler)
    
    return logger

def configure_third_party_loggers():
    """
    Configure third-party loggers to reduce noise.
    """
    for lib in ['botocore', 'boto3', 'urllib3', 'patchright', 'asyncio']:
        logging.getLogger(lib).setLevel(logging.WARNING)
