"""
fallback_fetcher.py

A simple progressive fetcher that tries different fetching methods in sequence:
1. First try with regular HTTP requests
2. If that returns a 403 status code, try with curl requests
3. If that still returns a 403, use Playwright as a last resort

Note: If a timeout error occurs with any fetcher, we immediately return an error
response instead of trying other fetchers.
"""

import asyncio

import httpx

from gtrex_scraper.models import FetcherResponse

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
        self.playwright_fetcher = PlaywrightFetcher(use_proxy)
        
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
        # Extract URL from metadata
        url = article_metadata.get("url", "")
        if not url:
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["No URL provided in metadata"]
            )
        
        tried_fetchers = []
        logger.info(f"Starting progressive fetch for {url}")

        # Check if this domain should use Playwright directly
        domain = extract_domain(url)
        if domain and any(domain.endswith(pd) for pd in self.PLAYWRIGHT_ONLY_DOMAINS):
            logger.info(f"Domain {domain} is configured to use Playwright directly")
            tried_fetchers.append("PlaywrightFetcher")
            try:
                playwright_response = await self.playwright_fetcher.fetch(article_metadata)
                if playwright_response.text:
                    logger.info(f"✅ Successfully fetched {url} with PlaywrightFetcher ({len(playwright_response.text)} bytes)")
                    # Update cache if callback provided
                    if self.cache_update_callback and domain:
                        self.cache_update_callback(domain, "PlaywrightFetcher")
                    return playwright_response
                else:
                    logger.warning(f"PlaywrightFetcher failed for {url}")
            except Exception as e:
                logger.error(f"Error with PlaywrightFetcher: {str(e)}")
            
            # If Playwright fails for a Playwright-only domain, return error
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["Playwright fetcher failed for Playwright-only domain"]
            )
        
        # Helper method to check if an exception is a timeout or connection error
        def is_timeout_or_connection_error(exception):
            """Check if an exception is a timeout or connection error."""
            error_str = str(exception).lower()
            
            # If error message is empty, treat as a timeout
            if not error_str:
                return True
                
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
            
            # Check if any indicator is in the error message
            return any(indicator in error_str for indicator in error_indicators)
        
        # 1. First try with regular HTTP requests
        http_response = None
        try:
            logger.info(f"Step 1: Attempting to fetch {url} with HttpFetcher")
            tried_fetchers.append("HttpFetcher")
            http_response = await self.http_fetcher.fetch(article_metadata)

            if self._is_valid_response(http_response):
                logger.info(f"✅ Successfully fetched {url} with HttpFetcher")
                # Update cache if callback provided
                if self.cache_update_callback and domain:
                    self.cache_update_callback(domain, "HttpFetcher")
                return http_response
            else:
                logger.warning(f"HttpFetcher failed to return valid content for {url}")

        except Exception as e:
            logger.error(f"Error with HttpFetcher: {str(e)}")
            # If it's a timeout or connection error, return immediately with an error response
            if is_timeout_or_connection_error(e) or isinstance(e, asyncio.TimeoutError | TimeoutError):
                logger.warning(f"⏱️ Timeout or connection error detected with HttpFetcher for {url}, skipping other fetchers")
                return self.create_response(
                    content_type="error",
                    article_metadata=article_metadata,
                    errors=[f"Timeout or connection error with HttpFetcher: {str(e)}"]
                )
        
        # 2. Next, try with curl_cffi
        curl_response = None
        try:
            logger.info(f"Step 2: Attempting to fetch {url} with CurlFetcher")
            tried_fetchers.append("CurlFetcher")
            curl_response = await self.curl_fetcher.fetch(article_metadata)
            if self._is_valid_response(curl_response):
                logger.info(f"✅ Successfully fetched {url} with CurlFetcher")
                # Update cache if callback provided
                if self.cache_update_callback and domain:
                    self.cache_update_callback(domain, "CurlFetcher")
                return curl_response
            else:
                logger.warning(f"CurlFetcher failed to return valid content for {url}")

        except Exception as e:
            logger.error(f"Error with CurlFetcher: {str(e)}")
            # If it's a timeout or connection error, return immediately with an error response
            if is_timeout_or_connection_error(e) or isinstance(e, asyncio.TimeoutError | TimeoutError):
                logger.warning(f"⏱️ Timeout or connection error detected with CurlFetcher for {url}, skipping other fetchers")
                return self.create_response(
                    content_type="error",
                    article_metadata=article_metadata,
                    errors=[f"Timeout or connection error with CurlFetcher: {str(e)}"]
                )
        
        # 3. As a last resort, use Playwright
        playwright_response = None
        try:
            logger.info(f"Step 3: Attempting to fetch {url} with PlaywrightFetcher")
            tried_fetchers.append("PlaywrightFetcher")
            playwright_response = await self.playwright_fetcher.fetch(article_metadata)
            if self._is_valid_response(playwright_response):
                logger.info(f"✅ Successfully fetched {url} with PlaywrightFetcher")
                # Update cache if callback provided
                if self.cache_update_callback and domain:
                    self.cache_update_callback(domain, "PlaywrightFetcher")
                return playwright_response
            else:
                logger.warning(f"PlaywrightFetcher failed to return valid content for {url}")
        except Exception as e:
            logger.error(f"Error with PlaywrightFetcher: {str(e)}")
            # If it's a timeout or connection error, return immediately with an error response
            if is_timeout_or_connection_error(e) or isinstance(e, asyncio.TimeoutError | TimeoutError):
                logger.warning(f"⏱️ Timeout or connection error detected with PlaywrightFetcher for {url}, skipping other fetchers")
                return self.create_response(
                    content_type="error",
                    article_metadata=article_metadata,
                    errors=[f"Timeout or connection error with PlaywrightFetcher: {str(e)}"]
                )
        
        # If we get here, all fetchers failed - log what we tried
        logger.error(f"⛔ All fetchers failed for {url}. Tried: {', '.join(tried_fetchers)}")
        
        # Try to return the best response we got, even if it wasn't great
        if playwright_response:
            logger.warning("Returning PlaywrightFetcher content as last resort")
            return playwright_response
        elif curl_response:
            logger.warning("Returning CurlFetcher content as last resort")
            return curl_response
        elif http_response:
            logger.warning("Returning HttpFetcher content as last resort")
            return http_response
        else:
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=[f"All fetchers failed for {url}"]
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
        # PDFs are always valid regardless of text length
        if response and response.content_type and "pdf" in response.content_type.lower():
            return True
        # For non-PDFs, check text length
        return response and response.text and len(response.text) > 20_000
