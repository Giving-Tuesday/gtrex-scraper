"""
oup_extractor.py

A domain-specific extractor for Oxford University Press (academic.oup.com) articles.
This extractor understands the specific structure of OUP pages
and extracts metadata like abstracts and keywords.
"""

import re

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class OUPExtractor(BaseExtractor):
    """
    Extracts metadata from Oxford University Press (academic.oup.com) article pages.
    OUP has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from academic.oup.com and the content contains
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
            
        # Check if domain is from OUP
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "academic.oup.com" not in domain.lower() and "academic.oup.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("section", class_=re.compile('abstract')))
            has_keywords = bool(soup.find("div", class_='kwd-group'))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Oxford University Press article pages.
        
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
            
            # Extract abstract - OUP typically has the abstract in a section with 'abstract' in the class
            abstract_section = soup.find("section", class_=re.compile('abstract'))
            if abstract_section:
                metadata_result["abstractNote"] = abstract_section.get_text(strip=True)
            
            # Extract keywords from the keyword group div
            keywords_div = soup.find("div", class_='kwd-group')
            if keywords_div and keywords_div.find_all("a"):
                metadata_result["tags"] = [keyword.get_text(strip=True) for keyword in keywords_div.find_all("a") if keyword.string]
            
            return self.create_response(metadata=metadata_result)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from academic.oup.com {url}: {str(e)}"]
            )
