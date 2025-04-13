import logging
from pathlib import Path

from gtrex_scraper.utils import PROJECT_DIR

# Default log file in the root directory
DEFAULT_LOG_FILE = PROJECT_DIR / "scraper.log"


class SearchTermFilter(logging.Filter):
    """Filter that adds search term to log records"""
    def __init__(self, name='', search_term='N/A'):
        super().__init__(name)
        self.search_term = search_term
        
    def filter(self, record):
        record.search_term = self.search_term
        return True


class CustomFormatter(logging.Formatter):
    """Custom formatter that handles missing search_term attribute"""
    def format(self, record):
        if not hasattr(record, 'search_term'):
            record.search_term = 'N/A'
        return super().format(record)

def setup_logger(name=__name__, log_level=logging.DEBUG, log_file=DEFAULT_LOG_FILE):
    """Configure and return a logger with consistent settings
    
    Args:
        name: Logger name (usually __name__ from the calling module)
        log_level: Logging level for the logger
        log_file: Optional path to a log file
        
    Returns:
        Configured logger instance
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
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(formatter)
            file_handler.setLevel(log_level)
            logger.addHandler(file_handler)
        
        # Add console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(logging.WARNING)  # Only WARNING and above
        logger.addHandler(console_handler)
    
    return logger


def configure_third_party_loggers():
    """Configure third-party loggers to reduce noise"""
    for lib in ['botocore', 'boto3', 'urllib3']:
        logging.getLogger(lib).setLevel(logging.WARNING)
