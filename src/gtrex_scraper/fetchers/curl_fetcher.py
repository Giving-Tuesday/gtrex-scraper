"""
curl_fetcher.py

Fetches HTML or other text-based content using curl_cffi for sites that
may be more challenging with standard HTTP requests, or where impersonation
is desired. This is useful for bypassing certain site restrictions or
handling advanced session patterns.
"""

import asyncio

from curl_cffi import requests as curl_requests

from ..utils.logging_setup import setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

class CurlFetcher(BaseFetcher):
    def can_fetch(self, article_info) -> bool:
        """
        Decide which URLs or domains we want to handle with curl_cffi. We'll expand
        our list of domains that often require more robust fetching techniques.
        """
        url = article_info.get("url", "")
        domain = ""
        
        # Extract domain from URL if present
        if url and "//" in url:
            domain = url.split("//")[-1].split("/")[0].lower()
            domain = domain.replace("www.", "")
        elif "domain" in article_info:
            domain = article_info.get("domain", "").lower()
        
        # List of domains known to need or benefit from curl-based fetching
        challenging_domains = {
            "sciencedirect.com",
            "researchgate.net",
            "tandfonline.com",
            "springer.com",
            "jstor.org",
            "wiley.com",
            "onlinelibrary.wiley.com",
            "sage.com",
            "sagepub.com",
            "oxfordjournals.org",
            "academic.oup.com",
            "elsevier.com",
            "doi.org",  # DOI links that will redirect to various academic sites
            "10.1111"   # DOI prefix for Wiley
        }
        
        # Check if domain is in our list or contains any of these strings
        for challenging_domain in challenging_domains:
            if challenging_domain in domain:
                logger.info(f"CurlFetcher will handle {domain} as it's in our challenging domains list")
                return True
                
        return False

    async def fetch(self, url: str):
        """
        Uses curl_cffi to fetch content from the specified URL with browser impersonation.
        Returns the response text if successful, or an empty string on error.
        
        Args:
            url: The URL to fetch
            
        Returns:
            str: The fetched content as text, or empty string on failure
        """
        try:
            # Browser impersonation headers
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "sec-ch-ua": '" Not A;Brand";v="99", "Chromium";v="103", "Google Chrome";v="103"',
                "sec-ch-ua-platform": '"macOS"',
                "Upgrade-Insecure-Requests": "1",
                "Connection": "keep-alive",
                "Cache-Control": "max-age=0",
            }
            
            # We need to run curl requests in a thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: curl_requests.get(
                    url,
                    headers=headers,
                    allow_redirects=True,
                    impersonate="firefox133",
                    timeout=30
                )
            )
            
            if response.status_code == 200:
                content = response.text
                if content and len(content) > 100:  # Basic check for meaningful content
                    logger.info(f"CurlFetcher successfully fetched {url} ({len(content)} bytes)")
                    return content
                else:
                    logger.warning(f"CurlFetcher: Got 200 response but content too short ({len(content) if content else 0} bytes)")
            else:
                logger.warning(f"CurlFetcher: Got non-200 status code: {response.status_code} for {url}")
            
            # Return empty string for any failure case
            return ""
        except Exception as e:
            logger.error(f"CurlFetcher: Error fetching {url}: {str(e)}")
            return ""
