"""
Utils Module - Utility functions and helpers for the GTRex Scraper

This module contains utility functions, helpers, and shared code used
throughout the GTRex Scraper. It includes functions for URL parsing,
text processing, logging, and other common operations.

Key Components:
- Logging setup and configuration
- URL and domain extraction utilities
- Text processing and cleaning functions
- Common helper functions
"""

from .logging_setup import SearchTermFilter, configure_third_party_loggers, setup_logger
from .utils import (
    PROJECT_DIR,
    extract_doi,
    extract_domain,
    has_value,
    is_empty_or_nan,
    normalize,
)

__all__ = [
    "extract_domain",
    "extract_doi",
    "is_empty_or_nan",
    "has_value",
    "PROJECT_DIR",
    "setup_logger",
    "configure_third_party_loggers",
    "normalize",
    "SearchTermFilter"
]
