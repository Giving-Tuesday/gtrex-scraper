"""
guilfordjournals_extractor.py

A domain-specific extractor for Guilford Journals (guilfordjournals.com) articles.
This extractor understands the specific structure of Guilford Journals pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class GuilfordJournalsExtractor(BaseExtractor):
    """
    Extracts metadata from Guilford Journals (guilfordjournals.com) article pages.
    Guilford Journals has specific HTML structure for abstracts which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from guilfordjournals.com and the content contains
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
            
        # Check if domain is from guilfordjournals.com
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "guilfordjournals.com" not in domain.lower() and "guilfordjournals.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            return bool(soup.find("div", class_='abstractSection'))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Guilford Journals article pages.
        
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
            
            # Try to extract keywords - not specified in the reference, but checking common patterns
            # Check for meta tags with keywords
            keywords_meta = soup.find('meta', {'name': 'keywords'}) or soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and 'content' in keywords_meta.attrs:
                # Split by common delimiters: comma, semicolon
                if '; ' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split('; ')
                elif ';' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(';')
                elif ', ' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(', ')
                elif ',' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(',')
                else:
                    extracted_metadata["tags"] = [keywords_meta['content']]
            
            # Check for keyword elements
            keywords_section = soup.find("div", class_='kwdSection') or soup.find("div", class_='keywords')
            if keywords_section:
                keywords = keywords_section.find_all("li") or keywords_section.find_all("a")
                if keywords:
                    extracted_metadata["tags"] = [kw.get_text(strip=True) for kw in keywords]
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from guilfordjournals.com {url}: {str(e)}"]
            )
