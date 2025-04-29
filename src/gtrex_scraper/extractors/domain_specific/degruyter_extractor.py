"""
degruyter_extractor.py

A domain-specific extractor for De Gruyter (degruyter.com) articles and books.
This extractor understands the specific structure of De Gruyter pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class DeGruyterExtractor(BaseExtractor):
    """
    Extracts metadata from De Gruyter (degruyter.com) article and book pages.
    De Gruyter has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from degruyter.com and the content contains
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
            
        # Check if domain is from degruyter.com
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "degruyter.com" not in domain.lower() and "degruyter.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_about_book = bool(soup.find("h3", string='About this book'))
            has_keywords = bool(soup.find("meta", {'name': 'citation_keywords'}))
            
            return has_about_book or has_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from De Gruyter pages.
        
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
            
            # Initialize metadata dictionary
            extracted_metadata = {}
            
            # Extract abstract - look for "About this book" section
            about_book_heading = soup.find("h3", string='About this book')
            if about_book_heading and about_book_heading.parent:
                extracted_metadata["abstractNote"] = about_book_heading.parent.get_text(strip=True)
            
            if keyword_div:= soup.find("div",class_='keywords'):
                extracted_metadata['tags'] = [keyword.get_text(strip=True) for keyword in keyword_div.find_all("a")]
                
            if abstract_div := soup.find("div",class_='abstract'):
                extracted_metadata['abstractNote'] =abstract_div.get_text(strip=True)
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from degruyter.com {url}: {str(e)}"]
            )
