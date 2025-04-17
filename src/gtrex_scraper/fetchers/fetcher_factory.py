"""
fetcher_factory.py

Creates a fetcher based on article information.
Now simplified to use the FallbackFetcher which implements a simple progressive
fetching strategy based on HTTP status codes.
"""

from .base_fetcher import BaseFetcher
from .fallback_fetcher import FallbackFetcher


class FetcherFactory:
    def __init__(self):
        """
        Initialize the fetcher factory.
        """
        pass

    def create_fetcher(self, article_info) -> BaseFetcher:
        """
        Returns a FallbackFetcher that will try different fetching methods in sequence.

        Args:
            article_info (dict): May include keys like 'url', 'domain', etc.

        Returns:
            An instance of FallbackFetcher.
        """
        # Always return our FallbackFetcher that implements progressive fetching
        return FallbackFetcher()
