"""
tandfonline_extractor.py

A domain-specific extractor for Taylor & Francis Online (tandfonline.com) articles.
This extractor understands the specific structure of T&F pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class TandfonlineExtractor(BaseExtractor):
    """
    Extracts metadata from Taylor & Francis Online (tandfonline.com) article pages.
    T&F has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from tandfonline.com and the content contains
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
            
        # Check if domain is from tandfonline.com
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "tandfonline.com" not in domain.lower() and "tandfonline.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            return bool(soup.find(id='abstract') or soup.find("div", class_='hlFld-KeywordText'))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Taylor & Francis Online article pages.
        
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
            abstract_element = soup.find(id='abstract')
            if abstract_element and abstract_element.parent.find('p'):
                metadata["abstractNote"] = abstract_element.parent.find('p').get_text(strip=True)
            
            # Extract keywords
            keywords_element = soup.find("div", class_='hlFld-KeywordText')
            if keywords_element:
                metadata["tags"] = [keyword.get_text(strip=True) for keyword in keywords_element.find_all("li")]
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from tandfonline.com {url}: {str(e)}"]
            )
