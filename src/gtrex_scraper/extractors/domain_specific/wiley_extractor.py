"""
wiley_extractor.py

A domain-specific extractor for Wiley Online Library (onlinelibrary.wiley.com) articles.
This extractor understands the specific structure of Wiley pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class WileyExtractor(BaseExtractor):
    """
    Extracts metadata from Wiley Online Library (onlinelibrary.wiley.com) article pages.
    Wiley has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from onlinelibrary.wiley.com and the content contains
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
            
        # Check if domain is from wiley
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "onlinelibrary.wiley.com" not in domain.lower() and "onlinelibrary.wiley.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            return bool(soup.find("section", class_='article-section__abstract') or 
                        soup.find_all("meta", {'name': 'citation_keywords'}))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Wiley Online Library article pages.
        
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
            abstract_section = soup.find("section", class_='article-section__abstract')
            if abstract_section and abstract_section.find("div"):
                metadata["abstractNote"] = abstract_section.find("div").get_text(strip=True)
            
            # Extract keywords
            keyword_meta_tags = soup.find_all("meta", {'name': 'citation_keywords'})
            if keyword_meta_tags:
                metadata["tags"] = [tag['content'] for tag in keyword_meta_tags]
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from onlinelibrary.wiley.com {url}: {str(e)}"]
            )
