"""
Search Module - Search functionality for the GTRex Scraper

This module provides components for searching scholarly articles across various
sources, with a focus on Google Scholar. It handles search queries, result
parsing, and initial metadata extraction from search results.

Key Components:
- GoogleScholarFetcher: Specialized fetcher for Google Scholar search results
"""

from .google_scholar_fetcher import GoogleScholarFetcher

__all__ = [
    "GoogleScholarFetcher",
]
