"""
fast_playwright_fetcher.py

An optimized version of PlaywrightFetcher that uses page.request.get for
faster fetching of multiple URLs from the same domain, after a successful
Playwright navigation has been completed for that domain.
"""

import asyncio
from typing import Any

from ..models import FetcherResponse
from ..utils import extract_domain, setup_logger
from .base_fetcher import BaseFetcher, handle_fetcher_exceptions
from .playwright_fetcher import PlaywrightFetcher

logger = setup_logger(__name__)

# Cache of domain pages for fast fetch
_domain_page_cache: dict[str, dict[str, Any]] = {}
_domain_page_lock = asyncio.Lock()

class FastPlaywrightFetcher(BaseFetcher):
    """
    A specialized fetcher that uses Playwright's request API to quickly fetch
    content from domains that have already been accessed via Playwright.
    """
    def __init__(self, source_fetcher: PlaywrightFetcher = None, use_proxy: bool = None):
        super().__init__(use_proxy=use_proxy)
        self.playwright_fetcher = source_fetcher or PlaywrightFetcher(use_proxy=use_proxy)

    def can_fetch(self, article_info: dict) -> bool:
        url = article_info.get("url", "")
        if not url:
            return False
        domain = extract_domain(url)
        return domain in _domain_page_cache and _domain_page_cache[domain].get("page") is not None

    @staticmethod
    async def register_domain_page(domain: str, page: Any) -> None:
        async with _domain_page_lock:
            if domain not in _domain_page_cache:
                logger.info(f"⚡ Registering domain {domain} for fast Playwright fetching")
                _domain_page_cache[domain] = {
                    "page": page,
                    "last_used": asyncio.get_event_loop().time(),
                    "request_count": 0
                }

    @staticmethod
    async def get_domain_page(domain: str) -> Any:
        async with _domain_page_lock:
            info = _domain_page_cache.get(domain)
            if info:
                info["last_used"] = asyncio.get_event_loop().time()
                info["request_count"] = info.get("request_count", 0) + 1
                return info.get("page")
            return None

    @staticmethod
    async def bulk_fetch(
        urls: list[str],
        article_metadatas: list[dict[str, Any]]
    ) -> tuple[list[FetcherResponse], list[dict[str, Any]]]:
        """
        Fetch multiple URLs concurrently using the cached Playwright page.
        Returns (successful_responses, failed_metadatas).
        """
        if not urls or not article_metadatas:
            return [], article_metadatas
            
        # Verify all URLs are from same domain
        domains = set(extract_domain(url) for url in urls)
        if len(domains) != 1:
            logger.error(f"bulk_fetch requires all URLs from same domain, got: {domains}")
            error_response = [FetcherResponse.from_fetcher(
                raw=None,
                error=ValueError("InvalidDomainError: bulk_fetch requires all URLs from same domain"),
                article_metadata=article_metadatas[0],
                source=FastPlaywrightFetcher.__name__,
                proxy_used=False
            )]
            # Return error response and all article_metadatas for regular processing
            return error_response, article_metadatas
            
        domain = domains.pop()  # The one domain we have
        
        # Get the cached page for this domain
        page = await FastPlaywrightFetcher.get_domain_page(domain)
        
        if not page:
            logger.warning(f"No cached page for {domain}, cannot use bulk fetch")
            error_response = [FetcherResponse.from_fetcher(
                raw=None,
                error=ValueError(f"NoCachedPageError: No cached page for domain {domain}"),
                article_metadata=article_metadatas[0],
                source=FastPlaywrightFetcher.__name__,
                proxy_used=False
            )]
            # Return error response and all article_metadatas for regular processing
            return error_response, article_metadatas
        
        # Create tasks for concurrent fetching
        logger.info(f"⚡ Bulk fetching {len(urls)} URLs from {domain} concurrently")
        fetch_tasks = []
        
        for i, url in enumerate(urls):
            metadata = article_metadatas[i]
            task = asyncio.create_task(FastPlaywrightFetcher._fetch_one_url(page, url, metadata))
            fetch_tasks.append(task)
        
        # Execute all fetches concurrently
        results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
        
        # Process results
        successful_responses = []
        failed_metadatas = []
        
        for i, result in enumerate(results):
            if isinstance(result, Exception) or not result.text or result.content_type == "error":
                logger.error(f"Error in bulk fetch for {urls[i]}: {result if isinstance(result, Exception) else 'Invalid response'}")
                # Track failed article_metadata for retry
                failed_metadatas.append(article_metadatas[i])
            else:
                successful_responses.append(result)
        
        logger.info(f"Bulk fetch completed: {len(successful_responses)} successful, {len(failed_metadatas)} failed")
        return successful_responses, failed_metadatas

    @staticmethod
    async def _fetch_one_url(page, url, article_metadata):
        """Helper method to fetch a single URL using page.request.get."""
        fetcher = FastPlaywrightFetcher()
        
        try:
            logger.info(f"⚡ Using fast Playwright fetch for {url}")
            response = await page.request.get(url)
            
            if response.ok:
                # Get response text and headers
                text = await response.text()
                headers = {k.lower(): v for k, v in response.headers.items()}
                
                # Create a FetcherResponse
                fetcher_response = FetcherResponse.from_fetcher(
                    raw=response,
                    article_metadata=article_metadata,
                    source=FastPlaywrightFetcher.__name__,
                    proxy_used=fetcher.use_proxy,
                    fetcher_specific={
                        "status_code": response.status,
                        "headers": headers,
                        "url": url,
                        "proxy": fetcher.use_proxy,
                        "fast_fetch": True
                    }
                )
                
                logger.info(f"⚡ Successfully fast-fetched {url} ({len(text)} bytes)")
                return fetcher_response
            else:
                logger.warning(f"Fast fetch failed for {url} with status {response.status}")
                return FetcherResponse.from_fetcher(
                    raw=None,
                    error=ValueError(f"HTTPStatusError: Fast fetch failed with status {response.status}"),
                    article_metadata=article_metadata,
                    source=FastPlaywrightFetcher.__name__,
                    proxy_used=fetcher.use_proxy
                )
        except Exception as e:
            logger.error(f"Error in fast fetch for {url}: {e}")
            return FetcherResponse.from_fetcher(
                raw=None,
                error=ValueError(f"FetchError: Error in fast fetch: {str(e)}"),
                article_metadata=article_metadata,
                source=FastPlaywrightFetcher.__name__,
                proxy_used=fetcher.use_proxy
            )
    
    @handle_fetcher_exceptions
    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Fetch the article using the Playwright request API instead of browser navigation.
        
        Args:
            article_metadata: Dictionary containing article information including URL
            
        Returns:
            FetcherResponse: The standardized response object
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
        
        domain = extract_domain(url)
        if not domain:
            return FetcherResponse.from_fetcher(
                raw=None,
                error=ValueError("InvalidURLError: Could not extract domain from URL"),
                article_metadata=article_metadata,
                source=self.__class__.__name__,
                proxy_used=False
            )
        
        # Get the cached page for this domain
        page = await FastPlaywrightFetcher.get_domain_page(domain)
        
        if not page:
            # If no cached page, fall back to regular PlaywrightFetcher
            logger.warning(f"No cached page for {domain}, falling back to regular PlaywrightFetcher")
            return await self.playwright_fetcher.fetch(article_metadata)
        
        # Use the request API to fetch the URL
        logger.info(f"⚡ Using fast Playwright fetch for {url}")
        response = await page.request.get(url)
        
        if response.ok:
            # Get response text and headers
            text = await response.text()
            headers = {k.lower(): v for k, v in response.headers.items()}
            
            # Create a FetcherResponse
            fetcher_response = FetcherResponse.from_fetcher(
                raw=response,
                article_metadata=article_metadata,
                source=self.__class__.__name__,
                proxy_used=self.use_proxy,
                fetcher_specific={
                    "status_code": response.status,
                    "headers": headers,
                    "url": url,
                    "fast_fetch": True
                }
            )
            
            logger.info(f"⚡ Successfully fast-fetched {url} ({len(text)} bytes)")
            return fetcher_response
        else:
            # If request failed, fall back to regular PlaywrightFetcher
            logger.warning(f"Fast fetch failed for {url} with status {response.status}, falling back to regular PlaywrightFetcher")
            return await self.playwright_fetcher.fetch(article_metadata)
