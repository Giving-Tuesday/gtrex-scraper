"""
healthaffairs_extractor.py

A domain-specific extractor for Health Affairs (healthaffairs.org) articles.
This extractor understands the specific structure of Health Affairs pages
and extracts metadata like abstracts and keywords.
"""

import json
import re

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import find_largest_json_dict

from ..base_extractor import BaseExtractor


class HealthAffairsExtractor(BaseExtractor):
    """
    Extracts metadata from Health Affairs (healthaffairs.org) article pages.
    Health Affairs has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from healthaffairs.org and the content contains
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
            
        # Check if domain is from healthaffairs.org
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "healthaffairs.org" not in domain.lower() and "healthaffairs.org" not in url.lower():
            return False
            
        try:
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("div", class_='abstractSection'))
            has_datalayer = bool(soup.find("script", string=re.compile("window.dataLayer")))
            
            return has_abstract or has_datalayer
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Health Affairs article pages.
        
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
            
            # Extract keywords from dataLayer script
            datalayer_script = soup.find("script", string=re.compile("window.dataLayer"))
            if datalayer_script:
                try:
                    # Find the largest JSON dict in the script content
                    json_data = json.loads(find_largest_json_dict(datalayer_script.get_text(strip=True)))
                    
                    # Extract pageTopics if available
                    if 'pageTopics' in json_data:
                        extracted_metadata["tags"] = json_data['pageTopics'].split('|')
                except (json.JSONDecodeError, AttributeError):
                    # If JSON parsing fails, try to extract with regex
                    script_text = datalayer_script.get_text(strip=True)
                    page_topics_match = re.search(r'"pageTopics"\s*:\s*"([^"]+)"', script_text)
                    if page_topics_match:
                        extracted_metadata["tags"] = page_topics_match.group(1).split('|')
            
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from healthaffairs.org {url}: {str(e)}"]
            )
