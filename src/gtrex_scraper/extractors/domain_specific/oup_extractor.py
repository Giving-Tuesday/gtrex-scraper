"""
oup_extractor.py

A domain-specific extractor for Oxford University Press (academic.oup.com) articles.
This extractor understands the specific structure of OUP pages
and extracts metadata like abstracts and keywords.
"""

import re
from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class OUPExtractor(BaseExtractor):
    """
    Extracts metadata from Oxford University Press (academic.oup.com) article pages.
    OUP has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from academic.oup.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from OUP
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "academic.oup.com" not in domain.lower() and "academic.oup.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("section", class_=re.compile('abstract')))
            has_keywords = bool(soup.find("div", class_='kwd-group'))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Oxford University Press article pages.
        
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
            
            # Extract abstract - OUP typically has the abstract in a section with 'abstract' in the class
            abstract_section = soup.find("section", class_=re.compile('abstract'))
            if abstract_section:
                metadata_result["abstractNote"] = abstract_section.get_text(strip=True)
            
            # Extract keywords from the keyword group div
            keywords_div = soup.find("div", class_='kwd-group')
            if keywords_div and keywords_div.find_all("a"):
                metadata_result["tags"] = [keyword.string for keyword in keywords_div.find_all("a") if keyword.string]
            
            return metadata_result
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from academic.oup.com {url}: {e}")
            return None
