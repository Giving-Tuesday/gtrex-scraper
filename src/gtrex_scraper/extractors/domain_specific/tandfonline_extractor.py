"""
tandfonline_extractor.py

A domain-specific extractor for Taylor & Francis Online (tandfonline.com) articles.
This extractor understands the specific structure of T&F pages
and extracts metadata like abstracts and keywords.
"""

import re
from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class TandfonlineExtractor(BaseExtractor):
    """
    Extracts metadata from Taylor & Francis Online (tandfonline.com) article pages.
    T&F has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from tandfonline.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from tandfonline.com
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "tandfonline.com" not in domain.lower() and "tandfonline.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find(id='abstract') or soup.find("div", class_='hlFld-KeywordText'))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Taylor & Francis Online article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Extract metadata
            metadata = {}
            
            # Extract abstract
            abstract_element = soup.find(id='abstract')
            if abstract_element and abstract_element.parent.find('p'):
                metadata["abstractNote"] = abstract_element.parent.find('p').get_text(strip=True)
            
            # Extract keywords
            keywords_element = soup.find("div", class_='hlFld-KeywordText')
            if keywords_element:
                metadata["tags"] = [keyword.string for keyword in keywords_element.find_all("li")]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from tandfonline.com {url}: {e}")
            return None
