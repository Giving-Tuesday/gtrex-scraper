"""
mdpi_extractor.py

A domain-specific extractor for MDPI (mdpi.com) articles.
This extractor understands the specific structure of MDPI pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class MDPIExtractor(BaseExtractor):
    """
    Extracts metadata from MDPI (mdpi.com) article pages.
    MDPI has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the URL is from mdpi.com and the content contains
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
            
        # Check if domain is from MDPI
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "mdpi.com" not in domain.lower() and "mdpi.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("meta", {'name': 'dc.description'}))
            has_keywords = bool(soup.find_all('meta', {'name': 'dc.subject'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from MDPI article pages.
        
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
            metadata_result = {}
            
            # Extract abstract from meta tag
            abstract_meta = soup.find("meta", {'name': 'dc.description'})
            if abstract_meta and abstract_meta.get('content'):
                metadata_result["abstractNote"] = abstract_meta['content']
            
            # Extract keywords from meta tags
            keyword_metas = soup.find_all('meta', {'name': 'dc.subject'})
            if keyword_metas:
                metadata_result["tags"] = [tag['content'] for tag in keyword_metas if tag.get('content')]
            
            return self.create_response(metadata=metadata_result)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from mdpi.com {url}: {str(e)}"]
            )
