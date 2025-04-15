"""
GTRex Scraper - A Python package for extracting metadata from scholarly articles

This package provides tools for searching, fetching, extracting, and enriching
metadata from scholarly articles across various sources.
"""

from .core.metadata_service import MetadataService
from .search.google_scholar_fetcher import GoogleScholarFetcher

__version__ = "0.2.0"
__all__ = ["MetadataService", "GoogleScholarFetcher"]
