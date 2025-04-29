"""
bristoluniversitypress_extractor.py

A domain-specific extractor for Bristol University Press Digital (bristoluniversitypressdigital.com) articles.
This extractor understands the specific structure of Bristol University Press pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class BristolUniversityPressExtractor(BaseExtractor):
    """
    Extracts metadata from Bristol University Press Digital (bristoluniversitypressdigital.com) article pages.
    Bristol University Press has specific HTML structure for keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from bristoluniversitypressdigital.com and the content contains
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
            
        # Check if domain is from bristoluniversitypressdigital.com
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "bristoluniversitypressdigital.com" not in domain.lower() and "bristoluniversitypressdigital.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements - keywords
            has_keywords = bool(soup.find_all("keyword"))
            
            # Check for common abstract sections
            has_abstract = bool(
                soup.find("div", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find("section", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find(id=lambda i: i and 'abstract' in i.lower()) or
                soup.find("meta", {"name": "description"})
            )
            
            return has_keywords or has_abstract
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Bristol University Press Digital article pages.
        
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
            
            # Extract abstract - try various selectors commonly used for abstracts
            abstract = None
            
            # Try common abstract containers
            abstract_element = (
                soup.find("div", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find("section", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find(id=lambda i: i and 'abstract' in i.lower())
            )
            
            if abstract_element:
                # If we found an abstract container, extract the text
                abstract = abstract_element.get_text(strip=True)
            else:
                # Try meta description as fallback
                description_meta = soup.find("meta", {"name": "description"})
                if description_meta and 'content' in description_meta.attrs:
                    abstract = description_meta['content']
            
            if abstract:
                extracted_metadata["abstractNote"] = abstract
            
            # Extract keywords - using set to remove duplicates
            keyword_tags = soup.find_all("keyword")
            if keyword_tags:
                # Using a set comprehension to ensure unique keywords
                keywords: set[str] = {
                    kw.get_text(strip=True) for kw in keyword_tags 
                    if kw.get_text() and isinstance(kw.string, str)
                }
                extracted_metadata["tags"] = list(keywords)
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from bristoluniversitypressdigital.com {url}: {str(e)}"]
            )
