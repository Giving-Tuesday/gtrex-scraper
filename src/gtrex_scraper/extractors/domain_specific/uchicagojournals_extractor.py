"""
uchicagojournals_extractor.py

A domain-specific extractor for University of Chicago Journals (journals.uchicago.edu) articles.
This extractor understands the specific structure of UChicago Journals pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class UChicagoJournalsExtractor(BaseExtractor):
    """
    Extracts metadata from University of Chicago Journals (journals.uchicago.edu) article pages.
    UChicago Journals has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from journals.uchicago.edu and the content contains
        the expected elements.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        soup = fetcher_response.soup
        if not soup:
            return False
            
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "journals.uchicago.edu" not in domain.lower() and "journals.uchicago.edu" not in url.lower():
            return False
        
        return bool(soup.find("div", class_='abstractSection') or soup.find('meta', {'name': 'dc.Subject'}))

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from University of Chicago Journals article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            soup = fetcher_response.soup
            # Initialize metadata dictionary
            extracted_metadata = {}
            
            # Extract abstract
            abstract_element = soup.find("div", class_='abstractSection')
            if abstract_element:
                extracted_metadata["abstractNote"] = abstract_element.get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and 'content' in keywords_meta.attrs:
                # Split by "; " as specified in the reference
                extracted_metadata["tags"] = keywords_meta['content'].split('; ')
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(errors=[f"Extraction failed for {url}: {str(e)}"])
        
