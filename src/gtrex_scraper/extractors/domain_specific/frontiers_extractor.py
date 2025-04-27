"""
frontiers_extractor.py

A domain-specific extractor for Frontiers journals (frontiersin.org) articles.
This extractor understands the specific structure of Frontiers pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class FrontiersExtractor(BaseExtractor):
    """
    Extracts metadata from Frontiers (frontiersin.org and journal.frontiersin.org) article pages.
    Frontiers has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from frontiersin.org and the content contains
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
            
        # Check if domain is from frontiers
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "frontiersin.org" not in domain.lower() and "frontiersin.org" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_journal_structure = bool(soup.find("div", class_='JournalFullText') and 
                                        soup.find("div", class_='JournalAbstract'))
            
            has_keywords_meta = bool(soup.find('meta', {'name': 'keywords'}))
            
            return has_journal_structure or has_keywords_meta
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Frontiers article pages.
        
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
            journal_full_text = soup.find("div", class_='JournalFullText')
            if journal_full_text:
                journal_abstract = journal_full_text.find("div", class_='JournalAbstract')
                if journal_abstract and journal_abstract.find("p"):
                    metadata["abstractNote"] = journal_abstract.find("p").get_text(strip=True)
            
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
                errors=[f"Error extracting metadata from frontiersin.org {url}: {str(e)}"]
            )
