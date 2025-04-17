"""
healthaffairs_extractor.py

A domain-specific extractor for Health Affairs (healthaffairs.org) articles.
This extractor understands the specific structure of Health Affairs pages
and extracts metadata like abstracts and keywords.
"""

import json
import re
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor
from ...utils.utils import find_largest_json_dict

class HealthAffairsExtractor(BaseExtractor):
    """
    Extracts metadata from Health Affairs (healthaffairs.org) article pages.
    Health Affairs has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from healthaffairs.org and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from healthaffairs.org
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "healthaffairs.org" not in domain.lower() and "healthaffairs.org" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("div", class_='abstractSection'))
            has_dataLayer = bool(soup.find("script", string=re.compile("window.dataLayer")))
            
            return has_abstract or has_dataLayer
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Health Affairs article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
            
            # Initialize metadata dictionary
            extracted_metadata = {}
            
            # Extract abstract
            abstract_element = soup.find("div", class_='abstractSection')
            if abstract_element:
                extracted_metadata["abstractNote"] = abstract_element.get_text(strip=True)
            
            # Extract keywords from dataLayer script
            dataLayer_script = soup.find("script", string=re.compile("window.dataLayer"))
            if dataLayer_script:
                try:
                    # Find the largest JSON dict in the script content
                    json_data = json.loads(find_largest_json_dict(dataLayer_script.get_text(strip=True)))
                    
                    # Extract pageTopics if available
                    if 'pageTopics' in json_data:
                        extracted_metadata["tags"] = json_data['pageTopics'].split('|')
                except (json.JSONDecodeError, AttributeError):
                    # If JSON parsing fails, try to extract with regex
                    script_text = dataLayer_script.get_text(strip=True)
                    page_topics_match = re.search(r'"pageTopics"\s*:\s*"([^"]+)"', script_text)
                    if page_topics_match:
                        extracted_metadata["tags"] = page_topics_match.group(1).split('|')
            
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from healthaffairs.org {url}: {e}")
            return None
