"""
caching_fetcher_factory.py

An improved fetcher factory that remembers which fetcher worked best
for each domain, preventing unnecessary attempts with fetchers
known to fail for specific domains.
"""



from ..utils import extract_domain, setup_logger
from .base_fetcher import BaseFetcher
from .curl_fetcher import CurlFetcher
from .fallback_fetcher import FallbackFetcher
from .fast_playwright_fetcher import FastPlaywrightFetcher
from .http_fetcher import HttpFetcher
from .playwright_fetcher import PlaywrightFetcher
from .resolved_fetcher import ResolvedFetcher

logger = setup_logger(__name__)

class CachingFetcherFactory:
    """
    A factory that creates fetchers with domain-specific optimization.
    Remembers which fetcher worked best for each domain to avoid
    unnecessary fetching attempts.
    """
    
    def __init__(self, use_proxy=None):
        """
        Initialize the caching fetcher factory.
        Args:
            use_proxy: Whether to use a proxy for fetching
        """
        # Cache mapping domains to the best fetcher class for that domain
        self.domain_fetcher_cache: dict[str, str] = {}
        self.use_proxy = use_proxy
        
        # Predefined domain preferences based on known patterns
        self._initialize_domain_preferences()
        
        # Create singleton instances of specific fetchers
        self.http_fetcher = HttpFetcher(use_proxy=use_proxy)
        self.curl_fetcher = CurlFetcher(use_proxy=use_proxy)
        self.playwright_fetcher = PlaywrightFetcher(use_proxy=use_proxy)
        self.fast_playwright_fetcher = FastPlaywrightFetcher(self.playwright_fetcher, use_proxy=use_proxy)
        
        
        # For domains not in cache, use the standard fallback approach
        self.default_fallback_fetcher = None
    
    def _initialize_domain_preferences(self):
        """Initialize the cache with known domain preferences."""
        # Domains known to work best with Playwright
        playwright_domains = [
            "tandfonline.com",
            "researchgate.net",
            "sciencedirect.com", 
            "osf.io",
            "apha.confex.com"
        ]
        
        # Domains known to work best with Curl
        curl_domains = [
            "onlinelibrary.wiley.com",
            "journals.sagepub.com",
            "springer.com"
        ]
        
        # Populate the cache
        for domain in playwright_domains:
            self.domain_fetcher_cache[domain] = "PlaywrightFetcher"
            
        for domain in curl_domains:
            self.domain_fetcher_cache[domain] = "CurlFetcher"
    
    def get_domain(self, url: str) -> str | None:
        """Extract the domain from a URL."""
        return extract_domain(url)
    
    def update_cache(self, domain: str, fetcher_name: str):
        """
        Update the domain cache with a successful fetcher.
        
        Args:
            domain: The domain that was successfully fetched
            fetcher_name: The name of the successful fetcher
        """
        if domain and fetcher_name:
            if domain not in self.domain_fetcher_cache:
                logger.info(f"⭐ Learning that {domain} works best with {fetcher_name}")
                self.domain_fetcher_cache[domain] = fetcher_name
    
    def get_specialized_fetcher(self, fetcher_name: str, article_info=None) -> BaseFetcher:
        """
        Get a specific fetcher by name.
        
        Args:
            fetcher_name: The name of the fetcher to get
            
        Returns:
            An instance of the requested fetcher
        """
        if fetcher_name == "HttpFetcher":
            return self.http_fetcher
        elif fetcher_name == "CurlFetcher":
            return self.curl_fetcher
        elif fetcher_name == "PlaywrightFetcher":
            # Check if we can use FastPlaywrightFetcher instead
            if article_info:
                domain = extract_domain(article_info.get("url", ""))
                if domain and self.fast_playwright_fetcher.can_fetch(article_info):
                    logger.info(f"Using FastPlaywrightFetcher for {domain} instead of PlaywrightFetcher")
                    return self.fast_playwright_fetcher
            # Fall back to regular PlaywrightFetcher
            return self.playwright_fetcher
        else:
            # Default to fallback fetcher
            return self._get_fallback_fetcher()
    
    def _get_fallback_fetcher(self) -> BaseFetcher:
        """
        Get or create the default fallback fetcher.
        
        Returns:
            The default fallback fetcher
        """
        if self.default_fallback_fetcher is None:
            # Create a fallback fetcher with a cache update callback
            self.default_fallback_fetcher = FallbackFetcher(
                cache_update_callback=self.update_cache,
                use_proxy=self.use_proxy
            )
            
        return self.default_fallback_fetcher
            
    def create_fetcher(self, article_info) -> BaseFetcher:
        """
        Create a fetcher optimized for the article's domain.
        
        Args:
            article_info: Dictionary with article info, including URL
            
        Returns:
            A fetcher optimized for the article's domain
        """
        return self._create_fetcher(article_info)
    
    def _create_fetcher(self, article_info, check_fast_playwright=True) -> BaseFetcher:
        """
        Create a fetcher optimized for the article's domain.
        
        Args:
            article_info: Dictionary with article info, including URL
            
        Returns:
            A fetcher optimized for the article's domain
        """
        url = article_info.get("url", "")
        if not url:
            # No URL provided, use default fallback
            fetcher = self._get_fallback_fetcher()
        else:
            # Get the domain from the URL
            domain = self.get_domain(url)
            
            if domain and domain in self.domain_fetcher_cache:
                # We have a cached fetcher for this domain
                fetcher_name = self.domain_fetcher_cache[domain]
                logger.info(f"Using cached {fetcher_name} for {domain}")
                
                # Special case for PlaywrightFetcher - check if we can use fast version
                if check_fast_playwright and fetcher_name == "PlaywrightFetcher" and self.fast_playwright_fetcher.can_fetch(article_info):
                    logger.info(f"Using FastPlaywrightFetcher for {domain} instead of PlaywrightFetcher")
                    fetcher = self.fast_playwright_fetcher
                else:
                    fetcher = self.get_specialized_fetcher(fetcher_name, article_info)
            else:
                # No cached fetcher, use fallback with learning
                fetcher = self._get_fallback_fetcher()
        
        # Always wrap the fetcher with URL resolution
        return ResolvedFetcher(fetcher, use_proxy=self.use_proxy)