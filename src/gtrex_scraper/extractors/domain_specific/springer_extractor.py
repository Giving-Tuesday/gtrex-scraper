"""
springer_extractor.py

A domain-specific extractor for Springer (link.springer.com) articles.
This extractor understands the specific structure of Springer pages
and extracts metadata like abstracts and keywords.
"""

import json
import re

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class SpringerExtractor(BaseExtractor):
    """
    Extracts metadata from Springer (link.springer.com) article pages.
    Springer has specific HTML structure and JavaScript data for abstracts and keywords.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from link.springer.com and the content contains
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
            
        # Check if domain is from springer
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "link.springer.com" not in domain.lower() and "link.springer.com" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            return bool(soup.find(id='Abs1') or 
                        soup.find("section", {'data-title': 'About this book'}) or
                        soup.find("script", string=re.compile("window.dataLayer")))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Springer article pages.
        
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
            
            # Extract abstract - try different patterns since Springer has different layouts
            abstract_element = soup.find(id='Abs1')
            if abstract_element and abstract_element.parent:
                metadata["abstractNote"] = abstract_element.parent.get_text(strip=True)
            elif soup.find("section", {'data-title': 'About this book'}):
                metadata["abstractNote"] = soup.find("section", {'data-title': 'About this book'}).get_text(strip=True)
            
            # Extract keywords from dataLayer
            script = soup.find("script", string=re.compile("window.dataLayer"))
            if script:
                try:
                    # Extract the JSON data from the script
                    # The format is typically window.dataLayer = [...]; so we extract just the array
                    script_text = script.get_text(strip=True)
                    json_start = script_text.find('[')
                    json_end = script_text.rfind(']') + 1
                    
                    if json_start >= 0 and json_end > json_start:
                        json_data = script_text[json_start:json_end]
                        data_layer = json.loads(json_data)
                        
                        if data_layer and len(data_layer) > 0 and "Keywords" in data_layer[0]:
                            metadata["tags"] = data_layer[0]['Keywords'].split(", ")
                except Exception as e:
                    print(f"Error parsing dataLayer script in Springer page: {e}")
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from link.springer.com {url}: {str(e)}"]
            )
