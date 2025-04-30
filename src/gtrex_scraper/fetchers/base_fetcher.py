"""
base_fetcher.py

Defines an abstract base class for all fetcher implementations.
A fetcher is responsible for retrieving content from a URL (e.g., HTML, PDF, etc.).
"""

import functools
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiofiles
from sanitize_filename import sanitize

from ..models import FetcherResponse
from ..utils import (
    DOCUMENTS_DIR,
    get_oxylabs_proxy,
    has_value,
    setup_logger,
    user_agent,
)

logger = setup_logger(__name__)

def handle_fetcher_exceptions(fetch_method):
    @functools.wraps(fetch_method)
    async def wrapper(self, article_metadata, *args, **kwargs):
        try:
            return await fetch_method(self, article_metadata, *args, **kwargs)
        except Exception as e:
            url = article_metadata.get("url", "")
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=[{type(e).__name__: str(e)}],
                url=url,
            )
    return wrapper



class BaseFetcher(ABC):
    """
    Abstract base class for fetchers. Each fetcher must implement:
      1. can_fetch(article_info) -> bool
      2. fetch(url) -> str or dict
    """
    USE_PROXY = True
    PROXY_DOMAINS = set()
    NO_PROXY_DOMAINS = set()
    NO_HEADERS_DOMAINS = {
        "search.ebscohost.com",
    }

    SPECIAL_HEADERS_DOMAINS = { 
        "academia.edu": {
            "referer": "https://scholar.google.com/"
        }
    }
    USER_AGENT = user_agent
    def __init__(self, use_proxy: bool = None):
        """
        Initialize the base fetcher.
        
        Args:
            use_proxy: Override the class-level USE_PROXY setting
        """
        # Allow instance-level override of proxy setting
        self.use_proxy = use_proxy if use_proxy is not None else self.USE_PROXY
        self._proxy = None

    @property
    def proxy(self):
        """Get the proxy and configuration, fetching it only once."""
        if self.use_proxy and self._proxy is None:
            self._proxy = get_oxylabs_proxy()
        return self._proxy if self.use_proxy else None

    def should_use_proxy(self, url, article_metadata=None):
        """
        Determine if proxy should be used for the given URL.
        
        Args:
            url: The URL to check
            article_metadata: Optional article metadata that might contain pdf_url
                
        Returns:
            bool: True if proxy should be used, False otherwise
        """
        if not self.use_proxy:
            return False
        
        # Check for PDF-related conditions to skip proxy
        if article_metadata and has_value(article_metadata.get('pdf_url')) and url == article_metadata.get('pdf_url'):
            return False
            
        url_lower = url.lower()
        if 'pdf' in url_lower or 'viewcontent.cgi' in url_lower:
            return False
                
        domain = urlparse(url).netloc.lower()
        
        # Check specific domain rules
        if domain in self.NO_PROXY_DOMAINS:
            return False
        if self.PROXY_DOMAINS and domain not in self.PROXY_DOMAINS:
            return False
                
        return True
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
        
        headers.update({"User-Agent": self.USER_AGENT.random})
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
                # Use id from article metadata if available
                id = fetcher_response.article_metadata.get('id')
                if not id:
                    logger.warning(f"No id provided for PDF from {url}, using fallback naming")
                    id = url.split('/')[-1].replace('.', '_')
                
                filename = f"{id}.pdf"
                
                # Get query from article metadata
                query = fetcher_response.article_metadata.get('query')
                
                if query:
                    # Determine the output directory
                    # First look for an explicit directory in metadata
                    if 'directory' in fetcher_response.article_metadata:
                        directory = Path(fetcher_response.article_metadata['directory'])
                    # If not found, construct from query
                    else:
                        sanitized_query = sanitize(query.replace(' ', '_'))
                        directory = DOCUMENTS_DIR / sanitized_query
                    
                    # Create the path and ensure directory exists
                    filepath = directory / filename
                    filepath.parent.mkdir(parents=True, exist_ok=True)
                else:
                    # Use default path
                    filepath = DOCUMENTS_DIR / filename
                
                async with aiofiles.open(filepath, 'wb') as f:
                    await f.write(fetcher_response.content)

                # Add pdf_path to fetcher_specific
                fetcher_response.fetcher_specific["pdf_path"] = str(filepath)
                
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
                    errors: list[dict[str, str]] = None,
                    url: str = None,
                    status_code: int = None,
                    headers: dict = None,
                    headers_sent: dict = None,
                    final_url: str = None,
                    error: Exception = None) -> FetcherResponse:
        """
        Create a standardized FetcherResponse object.
        
        Args:
            content_type: The content type (e.g., 'html', 'pdf', 'json', 'error')
            content: The raw content as bytes
            text: The text content (if applicable)
            fetch_metadata: Metadata generated by the fetcher
            article_metadata: Original article metadata
            errors: List of error dictionaries encountered during fetching
            url: The URL that was fetched
            status_code: The HTTP status code
            headers: Response headers
            headers_sent: Request headers
            final_url: The final URL after redirects
            error: Exception that occurred during fetching
            
        Returns:
            FetcherResponse: A standardized response object
        """
        # Initialize errors if not provided
        if errors is None:
            errors = []
        
        # Convert any string errors to the new dictionary format
        for i, error_item in enumerate(errors):
            if isinstance(error_item, str):
                errors[i] = {"GenericError": error_item}
        
        # Extract URL from article_metadata if not explicitly provided
        if url is None:
            url = article_metadata.get("url", "") if article_metadata else ""
        
        # Create an error exception if errors exist but no exception was provided
        if error is None and errors:
            first_error = errors[0]
            error_key = list(first_error.keys())[0]
            error_msg = first_error.get(error_key, "Unknown error")
            error = ValueError(error_msg)
        
        # Use the unified from_fetcher method with explicit parameters
        return FetcherResponse.from_fetcher(
            raw=None,  # No raw response object
            article_metadata=article_metadata or {},
            source=self.__class__.__name__,
            proxy_used=self.should_use_proxy(url, article_metadata) if hasattr(self, "should_use_proxy") else self.use_proxy,
            fetcher_specific=fetch_metadata or {},
            error=error,
            content=content,
            text=text,
            content_type=content_type,
            url=url,
            status_code=status_code,
            headers=headers,
            headers_sent=headers_sent,
            final_url=final_url,
            errors=errors
        )
