"""
mdpi_extractor.py

A domain-specific extractor for MDPI (mdpi.com) articles.
This extractor understands the specific structure of MDPI pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class MDPIExtractor(BaseExtractor):
    """
    Extracts metadata from MDPI (mdpi.com) article pages.
    MDPI has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the URL is from mdpi.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from MDPI
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "mdpi.com" not in domain.lower() and "mdpi.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("meta", {'name': 'dc.description'}))
            has_keywords = bool(soup.find_all('meta', {'name': 'dc.subject'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from MDPI article pages.
        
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
            metadata_result = {}
            
            # Extract abstract from meta tag
            abstract_meta = soup.find("meta", {'name': 'dc.description'})
            if abstract_meta and abstract_meta.get('content'):
                metadata_result["abstractNote"] = abstract_meta['content']
            
            # Extract keywords from meta tags
            keyword_metas = soup.find_all('meta', {'name': 'dc.subject'})
            if keyword_metas:
                metadata_result["tags"] = [tag['content'] for tag in keyword_metas if tag.get('content')]
            
            return metadata_result
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from mdpi.com {url}: {e}")
            return None
