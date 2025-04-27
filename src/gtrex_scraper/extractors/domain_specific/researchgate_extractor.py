"""
researchgate_extractor.py

A domain-specific extractor for ResearchGate (researchgate.net) articles.
This extractor understands the specific structure of ResearchGate pages
and extracts metadata like abstracts.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class ResearchGateExtractor(BaseExtractor):
    """
    Extracts metadata from ResearchGate (researchgate.net) article pages.
    ResearchGate has specific HTML structure for abstracts.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from researchgate.net and the content contains
        the expected elements.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        # Check if domain is from ResearchGate
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "researchgate.net" not in domain.lower() and "researchgate.net" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            return bool(soup.find("div", itemprop="description"))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from ResearchGate article pages.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        try:
            # Get the soup object from the fetcher response
            soup = fetcher_response.soup
            if not soup:
                return self.create_response(errors=["No HTML content available"])
                
            # Extract metadata
            metadata = {}
            
            # Extract abstract
            description_div = soup.find("div", itemprop="description")
            if description_div:
                metadata["abstractNote"] = description_div.get_text(strip=True)
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from researchgate.net {url}: {str(e)}"]
            )
