"""
emerald_extractor.py

A domain-specific extractor for Emerald Insight (emerald.com) articles.
This extractor understands the specific structure of Emerald pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class EmeraldExtractor(BaseExtractor):
    """
    Extracts metadata from Emerald Insight (emerald.com) article pages.
    Emerald has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the URL is from emerald.com and the content contains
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
            
        # Check if domain is from Emerald
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "emerald.com" not in domain.lower() and "emerald.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("section", id='abstract'))
            has_keywords = bool(soup.find('meta', {'name': 'dc.Subject'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Emerald Insight article pages.
        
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
            
            # Extract abstract
            abstract_section = soup.find("section", id='abstract')
            if abstract_section:
                metadata_result["abstractNote"] = abstract_section.get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and keywords_meta.get('content'):
                # Keywords are typically comma-separated
                metadata_result["tags"] = [kw.strip() for kw in keywords_meta['content'].split(",")]
            
            return self.create_response(metadata=metadata_result)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from emerald.com {url}: {str(e)}"]
            )
