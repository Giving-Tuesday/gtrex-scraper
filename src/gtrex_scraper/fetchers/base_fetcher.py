"""
base_fetcher.py

Defines an abstract base class for all fetcher implementations.
A fetcher is responsible for retrieving content from a URL (e.g., HTML, PDF, etc.).
"""

from abc import ABC, abstractmethod
from urllib.parse import urlparse


class BaseFetcher(ABC):
    """
    Abstract base class for fetchers. Each fetcher must implement:
      1. can_fetch(article_info) -> bool
      2. fetch(url) -> str or dict
    """
    
    # Domains that should not receive headers
    NO_HEADERS_DOMAINS = {
        "search.ebscohost.com",
    }
    
    def should_use_headers(self, url):
        """
        Determine if headers should be used for the given URL.
        
        Args:
            url: The URL to check
            
        Returns:
            bool: True if headers should be used, False otherwise
        """
        domain = urlparse(url).netloc.lower()
        return not any(no_header_domain in domain for no_header_domain in self.NO_HEADERS_DOMAINS)
    
    def get_headers_for_url(self, url):
        """
        Get the appropriate headers for the given URL.
        If the fetcher has HEADERS defined and headers should be used for this URL,
        return the HEADERS. Otherwise, return None.
        
        Args:
            url: The URL to get headers for
            
        Returns:
            dict or None: Headers dict if headers should be used, None otherwise
        """
        if hasattr(self, 'HEADERS') and self.should_use_headers(url):
            return self.HEADERS
        return None
    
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
