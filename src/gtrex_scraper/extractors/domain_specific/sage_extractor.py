"""
sage_extractor.py

A domain-specific extractor for SAGE Journals (journals.sagepub.com) articles.
This extractor understands the specific structure of SAGE pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class SageExtractor(BaseExtractor):
    """
    Extracts metadata from SAGE Journals (journals.sagepub.com) article pages.
    SAGE has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from journals.sagepub.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from SAGE
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "journals.sagepub.com" not in domain.lower() and "journals.sagepub.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("section", id='abstract'))
            has_keywords = bool(soup.find('meta', {'name': 'dc.Subject'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from SAGE Journals article pages.
        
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
            abstract_section = soup.find("section", id='abstract')
            if abstract_section:
                metadata["abstractNote"] = abstract_section.get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and keywords_meta.get('content'):
                # Keywords are typically semicolon-separated
                metadata["tags"] = [kw.strip() for kw in keywords_meta['content'].split("; ")]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from journals.sagepub.com {url}: {e}")
            return None
