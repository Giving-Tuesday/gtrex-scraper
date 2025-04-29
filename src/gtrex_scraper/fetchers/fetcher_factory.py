"""
fetcher_factory.py

Creates a fetcher based on article information.
Now simplified to use the FallbackFetcher which implements a simple progressive
fetching strategy based on HTTP status codes.
"""

from .base_fetcher import BaseFetcher
from .fallback_fetcher import FallbackFetcher
from .resolved_fetcher import ResolvedFetcher


class FetcherFactory:
    def __init__(self, use_proxy=None):
        """
        Initialize the fetcher factory.
        Args:
            use_proxy: Whether to use a proxy for fetching
        """
        self.use_proxy = use_proxy

    def create_fetcher(self, article_info) -> BaseFetcher:
        """
        Returns a fetcher that implements progressive fetching and URL resolution.

        Args:
            article_info (dict): May include keys like 'url', 'domain', etc.

        Returns:
            An instance of ResolvedFetcher wrapping a FallbackFetcher.
        """
        # Create the base fallback fetcher
        base_fetcher = FallbackFetcher(use_proxy=self.use_proxy)
        
        # Wrap it in a ResolvedFetcher to add URL resolution
        resolved_fetcher = ResolvedFetcher(base_fetcher, use_proxy=self.use_proxy)
        
        return resolved_fetcher