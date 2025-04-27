"""
taylorfrancis_extractor.py

A domain-specific extractor for Taylor and Francis (taylorfrancis.com) articles.
This extractor understands the specific structure of TaylorFrancis pages
and extracts metadata like abstracts and keywords.
"""

import json

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class TaylorFrancisExtractor(BaseExtractor):
    """
    Extracts metadata from Taylor and Francis (taylorfrancis.com) article pages.
    Taylor and Francis has specific HTML structure for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the URL is from taylorfrancis.com and the content contains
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
        
        if "taylorfrancis.com" not in domain.lower() and "taylorfrancis.com" not in url.lower():
            return False
            
        try:
            has_book_content_abstract = bool(soup.find("div", class_="book-content"))
            has_jsonld_keywords = False
            if soup.find("script", type='application/ld+json'):
                try:
                    ld_json = json.loads(soup.find("script", type='application/ld+json').decode_contents())
                    has_jsonld_keywords = 'genre' in ld_json
                except Exception:
                    pass
            
            return has_book_content_abstract or has_jsonld_keywords
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from TaylorFrancis article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = fetcher_response.soup
                
            # Extract metadata
            metadata_result = {}
            
            if "abstractNote" not in metadata_result or not metadata_result["abstractNote"]:
                book_content = soup.find("div", class_="book-content")
                if book_content:
                    metadata_result["abstractNote"] = book_content.get_text(strip=True)
            
            if "tags" not in metadata_result or not metadata_result["tags"]:
                jsonld_script = soup.find("script", type='application/ld+json')
                if jsonld_script:
                    try:
                        ld_json = json.loads(jsonld_script.decode_contents())
                        if 'genre' in ld_json:
                            metadata_result["tags"] = ld_json['genre'].split(",")
                    except Exception:
                        pass
            
            return self.create_response(metadata=metadata_result)
        except Exception as e:
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(errors=[f"Extraction failed for {url}: {str(e)}"])
