"""
base_fetcher.py

Defines an abstract base class for all fetcher implementations.
A fetcher is responsible for retrieving content from a URL (e.g., HTML, PDF, etc.).
"""

from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse

import aiofiles

from ..models import FetcherResponse
from ..utils import DOCUMENTS_DIR, setup_logger

logger = setup_logger(__name__)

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

    SPECIAL_HEADERS_DOMAINS = { 
        "academia.edu": {
            "referer": "https://scholar.google.com/"
        }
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
        return the HEADERS with any domain-specific additions.
        
        Args:
            url: The URL to get headers for
            
        Returns:
            dict or None: Headers dict if headers should be used, None otherwise
        """
        if not self.should_use_headers(url):
            return None
            
        # Start with the default headers if defined
        headers = {}
        if hasattr(self, 'HEADERS'):
            headers = dict(self.HEADERS)
        
        # Check if this domain needs special headers
        domain = urlparse(url).netloc.lower()
        for special_domain, special_headers in self.SPECIAL_HEADERS_DOMAINS.items():
            if special_domain in domain:
                # Add the special headers
                headers.update(special_headers)
                break
        
        return headers if headers else {}


    async def handle_pdf_download(self, fetcher_response: FetcherResponse, url: str, metadata=None) -> FetcherResponse:
        """Save PDF content to disk if the content type is PDF."""
        content_type = fetcher_response.content_type.lower() if fetcher_response.content_type else ""
        is_pdf = 'application/pdf' in content_type or content_type.endswith('/pdf')
        
        if is_pdf and fetcher_response.content:
            try:
                # Use unique_id from article metadata if available
                unique_id = fetcher_response.article_metadata.get('unique_id')
                if not unique_id and metadata:
                    unique_id = metadata.get('unique_id')
                    
                if not unique_id:
                    logger.warning(f"No unique_id provided for PDF from {url}, using fallback naming")
                    unique_id = url.split('/')[-1].replace('.', '_')
                
                filename = f"{unique_id}.pdf"
                filepath = DOCUMENTS_DIR / filename
                

                async with aiofiles.open(filepath, 'wb') as f:
                    await f.write(fetcher_response.content)

                # Add pdf_path to fetch_metadata
                fetcher_response.fetch_metadata["pdf_path"] = str(filepath)
                
            except Exception as e:
                logger.error(f"Error saving PDF from {url}: {e}")
        
        return fetcher_response
    
    
    @abstractmethod
    def can_fetch(self, article_info) -> bool:
        """
        Determines if this fetcher is suitable for fetching the content
        specified in article_info. For example, a PDF fetcher might check
        if the URL ends with '.pdf' or if 'pdf_url' is specified.
        """
        pass

    @abstractmethod
    async def fetch(self, article_metadata: dict[str, Any]) -> FetcherResponse:
        """
        Performs the actual content retrieval based on article metadata.
        Returns a standardized FetcherResponse object.
        
        Args:
            article_metadata: Dictionary containing article information including URL
            
        Returns:
            FetcherResponse: Standardized response object
        """
        pass

    def create_response(self, 
                    content_type: str = "error",
                    content: bytes = None,
                    text: str = None,
                    fetch_metadata: dict = None,
                    article_metadata: dict = None,
                    errors: list[str] = None) -> FetcherResponse:
        """
        Create a standardized FetcherResponse object.
        
        Args:
            content_type: The content type (e.g., 'html', 'pdf', 'json', 'error')
            content: The raw content as bytes
            text: The text content (if applicable)
            fetch_metadata: Metadata generated by the fetcher
            article_metadata: Original article metadata
            errors: List of error messages encountered during fetching
            
        Returns:
            FetcherResponse: A standardized response object
        """
        # Initialize fetch_metadata if not provided
        if fetch_metadata is None:
            fetch_metadata = {}
        
        # Initialize errors if not provided
        if errors is None:
            errors = []
        
        # For backward compatibility, add the first error to fetch_metadata
        if errors and len(errors) > 0:
            fetch_metadata["error"] = errors[0]
        
        return FetcherResponse(
            content_type=content_type,
            content=content,
            text=text,
            fetch_metadata=fetch_metadata,
            article_metadata=article_metadata or {},
            source=self.__class__.__name__,
            errors=errors
        )