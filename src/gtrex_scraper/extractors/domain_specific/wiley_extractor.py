"""
wiley_extractor.py

A domain-specific extractor for Wiley Online Library (onlinelibrary.wiley.com) articles.
This extractor understands the specific structure of Wiley pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class WileyExtractor(BaseExtractor):
    """
    Extracts metadata from Wiley Online Library (onlinelibrary.wiley.com) article pages.
    Wiley has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from onlinelibrary.wiley.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from wiley
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "onlinelibrary.wiley.com" not in domain.lower() and "onlinelibrary.wiley.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find("section", class_='article-section__abstract') or 
                        soup.find_all("meta", {'name': 'citation_keywords'}))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Wiley Online Library article pages.
        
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
            abstract_section = soup.find("section", class_='article-section__abstract')
            if abstract_section and abstract_section.find("div"):
                metadata["abstractNote"] = abstract_section.find("div").get_text(strip=True)
            
            # Extract keywords
            keyword_meta_tags = soup.find_all("meta", {'name': 'citation_keywords'})
            if keyword_meta_tags:
                metadata["tags"] = [tag['content'] for tag in keyword_meta_tags]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from onlinelibrary.wiley.com {url}: {e}")
            return None
