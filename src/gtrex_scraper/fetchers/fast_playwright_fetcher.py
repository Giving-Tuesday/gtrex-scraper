"""
FastPlaywrightFetcher

An optimized version of PlaywrightFetcher that uses page.request.get for
faster fetching of multiple URLs from the same domain, after a successful
Playwright navigation has been completed for that domain.
"""

import asyncio

from ..models import FetcherResponse
from ..utils import extract_domain, setup_logger
from .base_fetcher import BaseFetcher
from .playwright_fetcher import PlaywrightFetcher

logger = setup_logger(name=__name__)

# Track domains that have been successfully accessed with Playwright
# and have a browser context we can reuse
_domain_page_cache = {}
_domain_page_lock = asyncio.Lock()

class FastPlaywrightFetcher(BaseFetcher):
    """
    A specialized fetcher that uses Playwright's request API to quickly fetch
    content from domains that have already been authenticated/CAPTCHAed through Playwright.
    This is much faster than full browser navigation for each URL.
    """
    
    def __init__(self, source_fetcher=None, use_proxy=None):
        """
        Initialize the fast Playwright fetcher.
        
        Args:
            source_fetcher: The original PlaywrightFetcher that successfully accessed this domain
            use_proxy: Whether to use a proxy for fetching
        """
        super().__init__(use_proxy=use_proxy)
        self.playwright_fetcher = source_fetcher or PlaywrightFetcher(use_proxy=self.use_proxy)
    
    def can_fetch(self, article_info) -> bool:
        """
        Check if this fetcher can fetch the given URL by checking if we have 
        an active browser session for the domain.
        
        Args:
            article_info: Dictionary with article information
            
        Returns:
            bool: True if we can fast-fetch this URL
        """
        url = article_info.get("url", "")
        if not url:
            return False
            
        domain = extract_domain(url)
        return domain in _domain_page_cache and _domain_page_cache[domain]["page"] is not None
    
    @staticmethod
    async def register_domain_page(domain, page):
        """
        Register a domain and its active page for fast fetching.
        
        Args:
            domain: The domain that was successfully accessed
            page: The Playwright page object that accessed it
        """
        async with _domain_page_lock:
            if domain not in _domain_page_cache:
                logger.info(f"⚡ Registering domain {domain} for fast Playwright fetching")
                _domain_page_cache[domain] = {
                    "page": page,
                    "last_used": asyncio.get_event_loop().time(),
                    "request_count": 0
                }
    
    @staticmethod
    async def get_domain_page(domain):
        """
        Get the cached page for a domain if it exists.
        
        Args:
            domain: The domain to get the page for
            
        Returns:
            The page object, or None if not found
        """
        async with _domain_page_lock:
            if domain in _domain_page_cache:
                page_info = _domain_page_cache[domain]
                page_info["last_used"] = asyncio.get_event_loop().time()
                page_info["request_count"] += 1
                return page_info["page"]
            return None
    
    @staticmethod
    async def bulk_fetch(urls: list[str], article_metadatas: list[dict]) -> tuple[list[FetcherResponse], list[dict]]:
        """
        Efficiently fetch multiple URLs from the same domain concurrently.
        
        Args:
            urls: List of URLs to fetch (all must be from the same domain)
            article_metadatas: List of article_metadata dicts corresponding to each URL
            
        Returns:
            A tuple containing:
            - List of successful FetcherResponse objects
            - List of article_metadata dicts for URLs that failed and need regular Playwright
        """
        if not urls or not article_metadatas:
            return []
            
        # Verify all URLs are from same domain
        domains = set(extract_domain(url) for url in urls)
        if len(domains) != 1:
            logger.error(f"bulk_fetch requires all URLs from same domain, got: {domains}")
            error_response = [FastPlaywrightFetcher().create_response(
                content_type="error",
                article_metadata=article_metadatas[0],
                errors=["bulk_fetch requires all URLs from same domain"]
            )]
            # Return error response and all article_metadatas for regular processing
            return error_response, article_metadatas
            
        domain = domains.pop()  # The one domain we have
        
        # Get the cached page for this domain
        page = await FastPlaywrightFetcher.get_domain_page(domain)
        
        if not page:
            logger.warning(f"No cached page for {domain}, cannot use bulk fetch")
            error_response = [FastPlaywrightFetcher().create_response(
                content_type="error",
                article_metadata=article_metadatas[0],
                errors=[f"No cached page for domain {domain}"]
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
                fetcher_response = fetcher.create_response(
                    content_type=headers.get('content-type', 'Unknown'),
                    text=text,
                    fetch_metadata={
                        "status_code": response.status,
                        "headers": headers,
                        "url": url,
                        "fast_fetch": True  # Mark this as a fast fetch
                    },
                    article_metadata=article_metadata
                )
                
                logger.info(f"⚡ Successfully fast-fetched {url} ({len(text)} bytes)")
                return fetcher_response
            else:
                logger.warning(f"Fast fetch failed for {url} with status {response.status}")
                raise Exception(f"Fast fetch failed with status {response.status}")
        except Exception as e:
            logger.error(f"Error in fast fetch for {url}: {e}")
            raise e
    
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
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["No URL provided in metadata"]
            )
        
        domain = extract_domain(url)
        if not domain:
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["Could not extract domain from URL"]
            )
        
        try:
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
                fetcher_response = self.create_response(
                    content_type=headers.get('content-type', 'Unknown'),
                    text=text,
                    fetch_metadata={
                        "status_code": response.status,
                        "headers": headers,
                        "url": url,
                        "fast_fetch": True  # Mark this as a fast fetch
                    },
                    article_metadata=article_metadata
                )
                
                logger.info(f"⚡ Successfully fast-fetched {url} ({len(text)} bytes)")
                return fetcher_response
            else:
                # If request failed, fall back to regular PlaywrightFetcher
                logger.warning(f"Fast fetch failed for {url} with status {response.status}, falling back to regular PlaywrightFetcher")
                return await self.playwright_fetcher.fetch(article_metadata)
                
        except Exception as e:
            logger.error(f"Error in FastPlaywrightFetcher for {url}: {e}")
            # Fall back to regular PlaywrightFetcher
            logger.warning(f"Falling back to regular PlaywrightFetcher for {url}")
            return await self.playwright_fetcher.fetch(article_metadata)