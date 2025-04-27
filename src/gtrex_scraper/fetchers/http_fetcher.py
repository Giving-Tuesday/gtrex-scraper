"""
http_fetcher.py

Fetches HTML or other text-based content via standard HTTP requests.
"""

import httpx

from ..models import FetcherResponse
from ..utils import setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)


class HttpFetcher(BaseFetcher):
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    

    def can_fetch(self, article_info) -> bool:
        """
        By default, we can attempt to fetch most URLs with HTTP, so
        let's simply return True. If you have more advanced logic
        (e.g., skip PDF URLs), include it here.
        """
        url = article_info.get("url", "")
        return bool(url)

    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Use httpx to fetch the content at the specified URL.
        """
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
            
            async with httpx.AsyncClient(follow_redirects=True) as client:
                resp = await client.get(url, headers=headers, timeout=30.0)
            
                if resp.status_code == 200:
                    # Create a FetcherResponse with dual metadata
                    fetcher_response = self.create_response(
                        content_type=resp.headers.get('Content-Type','Unknown'),
                        content=resp.content,
                        text=resp.text,
                        fetch_metadata={
                            "status_code": resp.status_code,
                            "headers": dict(resp.headers),
                            "url": str(resp.url)
                        },
                        article_metadata=article_metadata
                    )
                    
                    # Handle PDF download if needed
                    return await self.handle_pdf_download(fetcher_response, url, article_metadata)
                else:
                    logger.warning(f"Got non-200 status code: {resp.status_code} for {url}")
                    return self.create_response(
                        content_type="error",
                        article_metadata=article_metadata,
                        fetch_metadata={"status_code": resp.status_code},
                        errors=[f"Non-200 status code: {resp.status_code}"]
                    )
        except Exception as e:
            logger.error(f"Error fetching {url}: {str(e)}")
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=[str(e)]
            )
