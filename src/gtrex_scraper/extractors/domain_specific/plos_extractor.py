"""
plos_extractor.py

A domain-specific extractor for PLOS (dx.plos.org) articles.
This extractor understands the specific structure of PLOS pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class PlosExtractor(BaseExtractor):
    """
    Extracts metadata from PLOS (dx.plos.org) article pages.
    PLOS has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from PLOS and the content contains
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
            
        # Check if domain is from PLOS
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        # Check for PLOS domains
        plos_domains = ["plos.org", "journals.plos.org", "www.plos.org"]
        is_plos_domain = any(plos_d in domain.lower() for plos_d in plos_domains)
        is_plos_url = any(plos_d in url.lower() for plos_d in plos_domains)
        
        if not is_plos_domain and not is_plos_url:
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("div", class_='abstract-content'))
            has_keywords = bool(soup.find('meta', {'name': 'keywords'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from PLOS article pages.
        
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
            abstract_div = soup.find("div", class_='abstract-content')
            if abstract_div:
                metadata["abstractNote"] = abstract_div.get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'keywords'})
            if keywords_meta and keywords_meta.get('content'):
                # Keywords are typically comma-separated
                metadata["tags"] = [kw.strip() for kw in keywords_meta['content'].split(",")]
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from PLOS {url}: {str(e)}"]
            )
