"""
curl_fetcher.py

Fetches HTML or other text-based content using curl_cffi for sites that
may be more challenging with standard HTTP requests, or where impersonation
is desired. This is useful for bypassing certain site restrictions or
handling advanced session patterns.
"""

import asyncio

from curl_cffi import requests as curl_requests

from ..models import FetcherResponse
from ..utils import setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

class CurlFetcher(BaseFetcher):
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "sec-ch-ua": '" Not A;Brand";v="99", "Chromium";v="103", "Google Chrome";v="103"',
        "sec-ch-ua-platform": '"macOS"',
        "Upgrade-Insecure-Requests": "1",
        "Connection": "keep-alive",
        "Cache-Control": "max-age=0",
    }
    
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

    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        # Extract URL from metadata
        url = article_metadata.get("url", "")
        if not url:
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["No URL provided in metadata"]
            )
        
        try:
            headers = self.get_headers_for_url(url)
            
            # We need to run curl requests in a thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: curl_requests.get(
                    url,
                    headers=headers,
                    allow_redirects=True,
                    impersonate="firefox133" if headers else None,
                    timeout=30
                )
            )
            
            if response.status_code == 200:
                content = response.content
                if content and len(content) > 10_000:  # Basic check for meaningful content
                    logger.info(f"CurlFetcher successfully fetched {url} ({len(content)} bytes)")
                    
                    fetcher_response = self.create_response(
                        content_type=response.headers.get('Content-Type','Unknown'),
                        content=content,
                        text=response.text,
                        fetch_metadata={
                            "status_code": response.status_code,
                            "headers": dict(response.headers),
                            "url": response.url
                        },
                        article_metadata=article_metadata
                    )
                    
                    # Handle PDF download if needed
                    return await self.handle_pdf_download(fetcher_response, url, article_metadata)
                else:
                    logger.warning(f"CurlFetcher: Got 200 response but content too short ({len(content) if content else 0} bytes)")
            else:
                logger.warning(f"CurlFetcher: Got non-200 status code: {response.status_code} for {url}")
            
            # Return error response for any failure case
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                fetch_metadata={
                    "status_code": response.status_code if 'response' in locals() else None,
                },
                errors=["Content too short or non-200 status code"]
            )
        except Exception as e:
            logger.error(f"CurlFetcher: Error fetching {url}: {str(e)}")
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=[str(e)]
            )
