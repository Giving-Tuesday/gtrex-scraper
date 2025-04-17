"""
base_fetcher.py

Defines an abstract base class for all fetcher implementations.
A fetcher is responsible for retrieving content from a URL (e.g., HTML, PDF, etc.).
"""

from abc import ABC, abstractmethod


class BaseFetcher(ABC):
    """
    Abstract base class for fetchers. Each fetcher must implement:
      1. can_fetch(article_info) -> bool
      2. fetch(url) -> str or dict
    """
    
    @abstractmethod
    def can_fetch(self, article_info) -> bool:
        """
        Determines if this fetcher is suitable for fetching the content
        specified in article_info. For example, a PDF fetcher might check
        if the URL ends with '.pdf' or if 'pdf_url' is specified.
        """
        pass

    @abstractmethod
    async def fetch(self, url: str):
        """
        Performs the actual content retrieval from the specified URL.
        Returns either a string (e.g., HTML text) or a dict containing
        structured content (e.g., PDF bytes).
        """
        pass
