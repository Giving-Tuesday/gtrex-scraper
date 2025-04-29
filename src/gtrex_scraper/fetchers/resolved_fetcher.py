"""
resolved_fetcher.py

A fetcher decorator that adds URL resolution to any base fetcher.
"""

from urllib.parse import urlparse

from gtrex_scraper.models import FetcherResponse

from ..resolvers import ResolverFactory
from ..utils import setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(__name__)

class ResolvedFetcher(BaseFetcher):
    """
    A fetcher decorator that adds URL resolution capability to any base fetcher.
    First fetches with the base fetcher, then resolves the URL if needed, then fetches again.
    """
    
    def __init__(self, base_fetcher, use_proxy=None):
        """Initialize with a base fetcher to wrap."""
        super().__init__(use_proxy=use_proxy)
        self.base_fetcher = base_fetcher
        self.resolver_factory = ResolverFactory()
    
    def can_fetch(self, article_info) -> bool:
        """Delegate to the base fetcher."""
        return self.base_fetcher.can_fetch(article_info)
    
    
    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Fetch with URL resolution capability.
        
        Args:
            article_metadata: Dictionary containing article information including URL
            
        Returns:
            FetcherResponse: The standardized response object
        """
        # Extract URL from metadata
        url = article_metadata.get("url", "")
        if not url:
            return FetcherResponse(
                content_type="error",
                text="",
                fetch_metadata={"error": "No URL provided in metadata"},
                article_metadata=article_metadata,
                source=self.__class__.__name__,
                errors=["No URL provided in metadata"]
            )
        
        # First fetch with base fetcher
        initial_response = await self.base_fetcher.fetch(article_metadata)
        
        # If fetch failed or returned too little content, just return it
        if not initial_response.text or len(initial_response.text) < 100:
            return initial_response
        
        # Try to resolve the URL
        domain = urlparse(url).netloc.lower()
        resolver = self.resolver_factory.get_resolver(initial_response.text, domain)
        
        if resolver:
            try:
                resolved_url = resolver.resolve(initial_response.text, url)
                
                # If URL was changed, update metadata and fetch again
                if resolved_url != url:
                    logger.info(f"Resolved URL: {url} → {resolved_url}")
                    
                    # Update metadata
                    updated_metadata = dict(article_metadata)
                    updated_metadata['original_url'] = url
                    updated_metadata['url'] = resolved_url
                    
                    # Fetch from the resolved URL
                    resolved_response = await self.base_fetcher.fetch(updated_metadata)
                    
                    # Return the new content if it's valid, otherwise return the original
                    if resolved_response.text and len(resolved_response.text) > 100:
                        return resolved_response
                    else:
                        logger.warning(f"Failed to fetch resolved URL: {resolved_url}")
            except Exception as e:
                logger.error(f"Error during URL resolution: {str(e)}")
        
        # If no resolution happened or resolution failed, return the original content
        return initial_response
