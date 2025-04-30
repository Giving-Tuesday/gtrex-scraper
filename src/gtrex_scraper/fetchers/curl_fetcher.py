"""
curl_fetcher.py

Fetches HTML or other text-based content using curl_cffi for sites that
may be more challenging with standard HTTP requests, or where impersonation
is desired. This is useful for bypassing certain site restrictions or
handling advanced session patterns.
"""


from curl_cffi.requests import AsyncSession

from ..models import FetcherResponse
from ..utils import setup_logger, user_agent
from .base_fetcher import BaseFetcher, handle_fetcher_exceptions

logger = setup_logger(name=__name__)

class CurlFetcher(BaseFetcher):    
    def __init__(self, use_proxy=None):
        """Initialize the curl fetcher with an async session."""
        super().__init__(use_proxy=use_proxy)
        self.session = None
        self.user_agent = user_agent
    
    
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

    async def _get_session(self, impersonate=None):
        """Get or create the AsyncSession."""
        if self.session is None:
            self.session = AsyncSession(
                impersonate=impersonate
            )
        return self.session

    @handle_fetcher_exceptions
    async def fetch(self, article_metadata: dict) -> FetcherResponse:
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
        
        headers = self.get_headers_for_url(url)
        use_proxy = self.should_use_proxy(url, article_metadata)
        
        # Get or create the session with appropriate impersonation
        session = await self._get_session(
            impersonate="firefox133" if headers else None
        )
        
        # Use the async session directly
        response = await session.get(
            url,
            headers=headers,
            proxies=self.proxy['http'] if use_proxy else None,
            allow_redirects=True,
            timeout=30
        )
        
        if response.status_code == 200:
            content = response.content
            if content and len(content) > 20_000:  # Basic check for meaningful content
                logger.info(f"CurlFetcher successfully fetched {url} ({len(content)} bytes)")
                
                # Create a FetcherResponse with content and text properly set
                fetcher_response = FetcherResponse.from_fetcher(
                    raw=response,
                    article_metadata=article_metadata,
                    source=self.__class__.__name__,
                    proxy_used=use_proxy,
                    fetcher_specific={
                        "status_code": response.status_code,
                        "headers": dict(response.headers),
                        "url": response.url,
                        "proxy": use_proxy,
                    }
                )
                
                # Handle PDF download if needed
                return await self.handle_pdf_download(fetcher_response, url, article_metadata)
            else:
                logger.warning(f"CurlFetcher: Got 200 response but content too short ({len(content) if content else 0} bytes)")
        else:
            logger.warning(f"CurlFetcher: Got non-200 status code: {response.status_code} for {url}")
        
        # Return error response for any failure case
        return FetcherResponse.from_fetcher(
            raw=response if 'response' in locals() else None,
            error=ValueError("FetchError: Content too short or non-200 status code"),
            article_metadata=article_metadata,
            source=self.__class__.__name__,
            proxy_used=use_proxy,
            fetcher_specific={
                "status_code": response.status_code if 'response' in locals() else None,
                "proxy": use_proxy
            }
        )
    
    async def close(self):
        """Close the session if it exists."""
        if self.session:
            await self.session.close()
            self.session = None
