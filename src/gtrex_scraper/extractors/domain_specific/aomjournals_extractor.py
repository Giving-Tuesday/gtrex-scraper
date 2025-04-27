"""
aomjournals_extractor.py

A domain-specific extractor for Academy of Management Journals (journals.aom.org) articles.
This extractor understands the specific structure of AOM Journals pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class AOMJournalsExtractor(BaseExtractor):
    """
    Extracts metadata from Academy of Management Journals (journals.aom.org) article pages.
    AOM Journals has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from journals.aom.org and the content contains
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
            
        # Check if domain is from journals.aom.org
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "journals.aom.org" not in domain.lower() and "journals.aom.org" not in url.lower():
            return False
            
        try:
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("div", class_='abstractSection'))
            has_subject = bool(soup.find('meta', {'name': 'dc.Subject'}))
            
            return has_abstract or has_subject
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Academy of Management Journals article pages.
        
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
            
            # Extract abstract
            abstract_element = soup.find("div", class_='abstractSection')
            if abstract_element:
                extracted_metadata["abstractNote"] = abstract_element.get_text(strip=True)
            
            # Extract keywords from dc.Subject meta tag
            subject_meta = soup.find('meta', {'name': 'dc.Subject'})
            if subject_meta and 'content' in subject_meta.attrs:
                # Split by "; " as specified in the reference
                extracted_metadata["tags"] = subject_meta['content'].split('; ')
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from journals.aom.org {url}: {str(e)}"]
            )