"""
Scholar module - Google Scholar Fetcher

A module for fetching and parsing search results from Google Scholar.
"""

from gtrex_scraper.utils import configure_third_party_loggers, setup_logger

from .scholar_models import ResultCollection, ScholarQuery, ScholarResult
from .scholar_service import ScholarService

# Configure third-party loggers on import
configure_third_party_loggers()

__all__ = [
    'ScholarService', 
    'ScholarQuery', 
    'ScholarResult', 
    'ResultCollection',
    'setup_logger'
]
