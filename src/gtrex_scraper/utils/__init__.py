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
from pathlib import Path

from fake_useragent import UserAgent

from .logging_setup import SearchTermFilter, configure_third_party_loggers, setup_logger
from .utils import (
    classify_all_rows,
    compare_text_similarity,
    extract_doi,
    extract_domain,
    extract_values_ai,
    find_largest_json_dict,
    format_exception,
    get_oxylabs_proxy,
    has_value,
    is_empty_or_nan,
    load_dotenv,
    normalize,
    url_host_matches,
    validate_doi_field,
)

user_agent = UserAgent()
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
DOCUMENTS_DIR = PROJECT_DIR / "documents"
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv()

__all__ = [
    "user_agent",
    "extract_doi",
    "extract_domain",
    "extract_values_ai",
    "find_largest_json_dict",
    "has_value",
    "is_empty_or_nan",
    "normalize",
    "PROJECT_DIR",
    "DOCUMENTS_DIR",
    "setup_logger",
    "format_exception",
    "configure_third_party_loggers",
    "SearchTermFilter",
    "get_oxylabs_proxy",
    "compare_text_similarity",
    "classify_all_rows",
    "validate_doi_field",
    "url_host_matches",
]