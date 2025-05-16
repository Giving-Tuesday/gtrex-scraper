"""
fallback_fetcher.py

A simple progressive fetcher that tries different fetching methods in sequence:
1. First try with regular HTTP requests
2. If that returns a 403 status code, try with curl requests
3. If that still returns a 403, use Playwright as a last resort

Note: If a timeout error occurs with any fetcher, we immediately return an error
response instead of trying other fetchers.
"""


import httpx

from ..models import FetcherResponse
from ..utils import extract_domain, setup_logger
from .base_fetcher import BaseFetcher
from .curl_fetcher import CurlFetcher
from .http_fetcher import HttpFetcher
from .playwright_fetcher import PlaywrightFetcher

logger = setup_logger(name=__name__)

class FallbackFetcher(BaseFetcher):
    """
    A fetcher that tries different fetching methods in sequence based on status codes:
    1. First try with regular HTTP requests
    2. If that returns a 403 status code, try with curl requests
    3. If that still returns a 403, use Playwright as a last resort
    """
    PLAYWRIGHT_ONLY_DOMAINS = [
        "osf.io",
        "apha.confex.com",
        "europepmc.org"        
    ]

    def __init__(self, cache_update_callback=None, use_proxy=None):
        """
        Initialize the fallback fetcher with the sequence of fetchers to try.
        
        Args:
            cache_update_callback: Optional callback function to update domain-fetcher cache.
                                    Function signature: cache_update_callback(domain: str, fetcher_name: str)
            use_proxy: Whether to use a proxy for fetching
        """
        # Create instances of the fetchers we'll use
        self.http_fetcher = HttpFetcher(use_proxy)
        self.curl_fetcher = CurlFetcher(use_proxy)
        self.playwright_fetcher = PlaywrightFetcher(use_proxy=use_proxy)
        
        # Store the callback for cache updates
        self.cache_update_callback = cache_update_callback
    
    def can_fetch(self, article_info) -> bool:
        """
        This fetcher can handle any URL since it will try multiple methods.
        
        Args:
            article_info: Dictionary with article information
            
        Returns:
            bool: Always True as we can try multiple methods
        """
        return True
    
    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Try fetchers in sequence regardless of status codes.
        
        Args:
            article_metadata: Dictionary containing article information including URL
            
        Returns:
            FetcherResponse: The standardized response object
        """
        # Extract preferred fetcher if specified in metadata
        preferred_fetcher = article_metadata.pop('_preferred_fetcher', None)
        
        # Extract URL from metadata
        url = article_metadata.get("url", "")
        if not url:
            return FetcherResponse.from_fetcher(
                raw=None,
                error=ValueError("MissingURLError: No URL provided in metadata"),
                article_metadata=article_metadata,
                source=self.__class__.__name__,
                proxy_used=False
            )
        
        tried_fetchers = []
        logger.info(f"Starting progressive fetch for {url}")

        # Check if this domain should use Playwright directly
        domain = extract_domain(url)
        if domain and any(domain.endswith(pd) for pd in self.PLAYWRIGHT_ONLY_DOMAINS):
            logger.info(f"Domain {domain} is configured to use Playwright directly")
            tried_fetchers.append("PlaywrightFetcher")
            
            # For Playwright-only domains, we directly use the Playwright fetcher
            playwright_response = await self.playwright_fetcher.fetch(article_metadata)
            
            # Check if the response is valid
            if self._is_valid_response(playwright_response):
                logger.info(f"✅ Successfully fetched {url} with PlaywrightFetcher ({len(playwright_response.text or '')} bytes)")
                # Update cache if callback provided
                if self.cache_update_callback and domain:
                    self.cache_update_callback(domain, "PlaywrightFetcher")
                return playwright_response
            else:
                logger.warning(f"PlaywrightFetcher failed for Playwright-only domain {domain}")
                # If Playwright fails for a Playwright-only domain, return error
                if playwright_response.content_type == "error":
                    # Return the existing error response
                    return playwright_response
                else:
                    # Create a new error response
                    return FetcherResponse.from_fetcher(
                            raw=None,
                            error=ValueError("PlaywrightError: Playwright fetcher failed for Playwright-only domain"),
                            article_metadata=article_metadata,
                            source=self.__class__.__name__,
                            proxy_used=False
                        )
        
        # Determine the fetcher sequence based on preferred_fetcher
        fetchers_to_try = []
        if preferred_fetcher == "HttpFetcher":
            fetchers_to_try = [
                (self.http_fetcher, "HttpFetcher"),
                (self.curl_fetcher, "CurlFetcher"),
                (self.playwright_fetcher, "PlaywrightFetcher")
            ]
        elif preferred_fetcher == "CurlFetcher":
            fetchers_to_try = [
                (self.curl_fetcher, "CurlFetcher"),
                (self.http_fetcher, "HttpFetcher"),
                (self.playwright_fetcher, "PlaywrightFetcher")
            ]
        elif preferred_fetcher == "PlaywrightFetcher":
            fetchers_to_try = [
                (self.playwright_fetcher, "PlaywrightFetcher"),
                (self.http_fetcher, "HttpFetcher"),
                (self.curl_fetcher, "CurlFetcher")
            ]
        else:
            # Default sequence
            fetchers_to_try = [
                (self.http_fetcher, "HttpFetcher"),
                (self.curl_fetcher, "CurlFetcher"),
                (self.playwright_fetcher, "PlaywrightFetcher")
            ]
            
        logger.info(f"Using fetcher sequence: {[name for _, name in fetchers_to_try]}")
        
        # Try each fetcher in sequence
        last_response = None
        for fetcher, fetcher_name in fetchers_to_try:
            tried_fetchers.append(fetcher_name)
            # We don't use try/except here because individual fetchers already handle their own exceptions
            logger.info(f"Attempting to fetch {url} with {fetcher_name}")
            response = await fetcher.fetch(article_metadata)
            last_response = response  # Store even if not valid
            
            # Check if the response indicates a timeout or connection error
            if self._is_timeout_or_connection_error_response(response):
                logger.warning(f"⏱️ Timeout or connection error detected in {fetcher_name} response for {url}, skipping other fetchers")
                return response  # Return the error response directly
            
            # Check if the response is valid
            if self._is_valid_response(response):
                logger.info(f"✅ Successfully fetched {url} with {fetcher_name}")
                # Update cache if callback provided
                if self.cache_update_callback and domain:
                    self.cache_update_callback(domain, fetcher_name)
                return response
            else:
                logger.warning(f"{fetcher_name} failed to return valid content for {url}, trying next fetcher")
        
        # If we get here, all fetchers failed - log what we tried
        logger.error(f"⛔ All fetchers failed for {url}. Tried: {', '.join(tried_fetchers)}")
        
        # Try to return the best response we got, even if it wasn't great
        if last_response:
            logger.warning(f"Returning {last_response.source} content as last resort")
            return last_response
        else:
            return FetcherResponse.from_fetcher(
                    raw=None,
                    error=ValueError(f"FetchError: All fetchers failed for {url}"),
                    article_metadata=article_metadata,
                    source=self.__class__.__name__,
                    proxy_used=self.should_use_proxy(url, article_metadata)
                )
        
    async def _check_status_code(self, url):
        """
        Check the HTTP status code of a URL.
        
        Args:
            url: The URL to check
            
        Returns:
            int: The HTTP status code
        """
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
            }
            
            async with httpx.AsyncClient(follow_redirects=True) as client:
                resp = await client.head(url, headers=headers, follow_redirects=True)
                return resp.status_code
        except Exception:
            return 0  # Return 0 for any error

    @staticmethod
    def _is_valid_response(response):
        """Check if a response is valid (either a PDF or has sufficient text)"""
        # Check for error responses
        if response and response.content_type == "error":
            return False
            
        # PDFs are always valid regardless of text length
        if response and response.content_type and "pdf" in response.content_type.lower():
            return True
            
        # For non-PDFs, check text length
        return response and response.text and len(response.text) > 20_000
        
    def _is_timeout_or_connection_error_response(self, response):
        """Check if a response object indicates a timeout or connection error."""
        # Check for errors array
        if response and response.errors:
            # Check for timeout error types
            timeout_error_types = [
                "TimeoutError", "ConnectTimeout", "ReadTimeout", "ConnectionError",
                "ConnectionRefusedError", "ConnectionResetError", "ConnectionAbortedError"
            ]
            
            # Check if any error has a timeout error type
            for error_dict in response.errors:
                for error_type in error_dict.keys():
                    if error_type in timeout_error_types:
                        return True
            
            # Check error messages for timeout indicators
            error_text = " ".join([
                message for error_dict in response.errors 
                for message in error_dict.values()
            ]).lower()
            
            # Indicators for timeout or connection issues
            error_indicators = [
                # Timeout indicators
                "timeout", "timed out", "read timeout", "connect timeout",
                "connection timeout", "operation timed out",
                # Connection error indicators
                "connection reset", "connection refused", "connection error",
                "failed to connect", "connection closed", "recv failure",
                "connection aborted", "eof", "broken pipe"
            ]
            
            return any(indicator in error_text for indicator in error_indicators)
        
        # No errors found that indicate timeout/connection error
        return False
