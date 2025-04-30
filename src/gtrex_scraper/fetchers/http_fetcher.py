"""
http_fetcher.py

Fetches HTML or other text-based content via standard HTTP requests.
"""

import httpx

from ..models import FetcherResponse
from ..utils import setup_logger
from .base_fetcher import BaseFetcher, handle_fetcher_exceptions

logger = setup_logger(name=__name__)


class HttpFetcher(BaseFetcher):
    

    def __init__(self, use_proxy=None):
        """Initialize the HTTP fetcher."""
        super().__init__(use_proxy=use_proxy)


    def can_fetch(self, article_info) -> bool:
        """
        By default, we can attempt to fetch most URLs with HTTP, so
        let's simply return True. If you have more advanced logic
        (e.g., skip PDF URLs), include it here.
        """
        url = article_info.get("url", "")
        return bool(url)

    @handle_fetcher_exceptions
    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Use httpx to fetch the content at the specified URL.
        """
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
        proxy = self.proxy['http']['http'] if self.should_use_proxy(url, article_metadata) else None
        
        async with httpx.AsyncClient(proxy=proxy, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers, timeout=30.0)
        
            if resp.status_code == 200:
                # Create a FetcherResponse using the from_fetcher method
                fetcher_response = FetcherResponse.from_fetcher(
                    raw=resp,
                    article_metadata=article_metadata,
                    source=self.__class__.__name__,
                    proxy_used=proxy is not None
                )
                
                # Handle PDF download if needed
                return await self.handle_pdf_download(fetcher_response, url, article_metadata)
            else:
                logger.warning(f"Got non-200 status code: {resp.status_code} for {url}")
                return FetcherResponse.from_fetcher(
                    raw=resp,
                    error=ValueError(f"HTTPStatusError: Non-200 status code: {resp.status_code}"),
                    article_metadata=article_metadata,
                    source=self.__class__.__name__,
                    proxy_used=proxy is not None
                )
