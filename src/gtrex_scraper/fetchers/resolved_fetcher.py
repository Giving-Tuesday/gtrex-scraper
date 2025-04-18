"""
resolved_fetcher.py

A fetcher decorator that adds URL resolution to any base fetcher.
"""

from urllib.parse import urlparse

from ..utils.logging_setup import setup_logger
from ..resolvers.resolver_factory import ResolverFactory
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

class ResolvedFetcher(BaseFetcher):
    """
    A fetcher decorator that adds URL resolution capability to any base fetcher.
    First fetches with the base fetcher, then resolves the URL if needed, then fetches again.
    """
    
    def __init__(self, base_fetcher):
        """Initialize with a base fetcher to wrap."""
        self.base_fetcher = base_fetcher
        self.resolver_factory = ResolverFactory()
    
    def can_fetch(self, article_info) -> bool:
        """Delegate to the base fetcher."""
        return self.base_fetcher.can_fetch(article_info)
    
    async def fetch(self, url: str, article_info=None):
        """
        Fetch with URL resolution capability.
        
        Args:
            url: The URL to fetch
            article_info: Optional metadata dictionary to update
            
        Returns:
            The fetched content after URL resolution if needed
        """
        # Initialize article_info if not provided
        if article_info is None:
            article_info = {}
        
        # First fetch with base fetcher
        initial_content = await self.base_fetcher.fetch(url)
        
        # If fetch failed or returned too little content, just return it
        if not initial_content or len(initial_content) < 100:
            return initial_content
        
        # Try to resolve the URL
        domain = urlparse(url).netloc.lower()
        resolver = self.resolver_factory.get_resolver(initial_content, domain)
        
        if resolver:
            try:
                resolved_url = resolver.resolve(initial_content, url)
                
                # If URL was changed, update article_info and fetch again
                if resolved_url != url:
                    logger.info(f"Resolved URL: {url} → {resolved_url}")
                    
                    # Update article_info if provided
                    if article_info is not None:
                        article_info['original_url'] = url
                        article_info['url'] = resolved_url
                    
                    # Fetch from the resolved URL
                    resolved_content = await self.base_fetcher.fetch(resolved_url)
                    
                    # Return the new content if it's valid, otherwise return the original
                    if resolved_content and len(resolved_content) > 100:
                        return resolved_content
                    else:
                        logger.warning(f"Failed to fetch resolved URL: {resolved_url}")
            except Exception as e:
                logger.error(f"Error during URL resolution: {str(e)}")
        
        # If no resolution happened or resolution failed, return the original content
        return initial_content