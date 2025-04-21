"""
fallback_fetcher.py

A simple progressive fetcher that tries different fetching methods in sequence:
1. First try with regular HTTP requests
2. If that returns a 403 status code, try with curl requests
3. If that still returns a 403, use Playwright as a last resort
"""
import httpx

from ..utils.logging_setup import setup_logger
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
    
    def __init__(self):
        """
        Initialize the fallback fetcher with the sequence of fetchers to try.
        """
        # Create instances of the fetchers we'll use
        self.http_fetcher = HttpFetcher()
        self.curl_fetcher = CurlFetcher()
        self.playwright_fetcher = PlaywrightFetcher()
    
    def can_fetch(self, article_info) -> bool:
        """
        This fetcher can handle any URL since it will try multiple methods.
        
        Args:
            article_info: Dictionary with article information
            
        Returns:
            bool: Always True as we can try multiple methods
        """
        return True

    async def fetch(self, url: str):
        """
        Try fetchers in sequence regardless of status codes.
        
        Args:
            url: The URL to fetch
            
        Returns:
            The content from the first successful fetcher, or empty string if all fail
        """
        tried_fetchers = []
        logger.info(f"Starting progressive fetch for {url}")
        
        # 1. First try with regular HTTP requests
        http_content = ""
        try:
            logger.info(f"Step 1: Attempting to fetch {url} with HttpFetcher")
            tried_fetchers.append("HttpFetcher")
            http_content = await self.http_fetcher.fetch(url)
            if http_content and len(http_content) > 100:
                logger.info(f"✅ Successfully fetched {url} with HttpFetcher ({len(http_content)} bytes)")
                return http_content
            else:
                logger.warning(f"HttpFetcher failed to return sufficient content for {url}")
        except Exception as e:
            logger.error(f"Error with HttpFetcher: {str(e)}")
        
        # 2. Next, try with curl_cffi (mimics browsers' TLS/JA3 and HTTP/2 fingerprints)
        curl_content = ""
        try:
            logger.info(f"Step 2: Attempting to fetch {url} with CurlFetcher")
            tried_fetchers.append("CurlFetcher")
            curl_content = await self.curl_fetcher.fetch(url)
            if curl_content and len(curl_content) > 100:
                logger.info(f"✅ Successfully fetched {url} with CurlFetcher ({len(curl_content)} bytes)")
                return curl_content
            else:
                logger.warning(f"CurlFetcher failed to return sufficient content for {url}")
        except Exception as e:
            logger.error(f"Error with CurlFetcher: {str(e)}")
        
        # 3. As a last resort, use Playwright
        playwright_content = ""
        try:
            logger.info(f"Step 3: Attempting to fetch {url} with PlaywrightFetcher")
            tried_fetchers.append("PlaywrightFetcher")
            playwright_content = await self.playwright_fetcher.fetch(url)
            if playwright_content and len(playwright_content) > 100:
                logger.info(f"✅ Successfully fetched {url} with PlaywrightFetcher ({len(playwright_content)} bytes)")
                return playwright_content
            else:
                logger.warning(f"PlaywrightFetcher failed to return sufficient content for {url}")
        except Exception as e:
            logger.error(f"Error with PlaywrightFetcher: {str(e)}")
        
        # If we get here, all fetchers failed - log what we tried
        logger.error(f"⛔ All fetchers failed for {url}. Tried: {', '.join(tried_fetchers)}")
        
        # Try to return the best content we got, even if it wasn't great
        if playwright_content:
            logger.warning(f"Returning insufficient PlaywrightFetcher content as last resort ({len(playwright_content)} bytes)")
            return playwright_content
        elif curl_content:
            logger.warning(f"Returning insufficient CurlFetcher content as last resort ({len(curl_content)} bytes)")
            return curl_content
        elif http_content:
            logger.warning(f"Returning insufficient HttpFetcher content as last resort ({len(http_content)} bytes)")
            return http_content
        else:
            return ""
        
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
