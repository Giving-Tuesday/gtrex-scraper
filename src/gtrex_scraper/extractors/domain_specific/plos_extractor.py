"""
plos_extractor.py

A domain-specific extractor for PLOS (dx.plos.org) articles.
This extractor understands the specific structure of PLOS pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class PlosExtractor(BaseExtractor):
    """
    Extracts metadata from PLOS (dx.plos.org) article pages.
    PLOS has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from PLOS and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from PLOS
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        # Check for PLOS domains
        plos_domains = ["plos.org", "journals.plos.org", "www.plos.org"]
        is_plos_domain = any(plos_d in domain.lower() for plos_d in plos_domains)
        is_plos_url = any(plos_d in url.lower() for plos_d in plos_domains)
        
        if not is_plos_domain and not is_plos_url:
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_abstract = bool(soup.find("div", class_='abstract-content'))
            has_keywords = bool(soup.find('meta', {'name': 'keywords'}))
            
            return has_abstract or has_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from PLOS article pages.
        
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
            abstract_div = soup.find("div", class_='abstract-content')
            if abstract_div:
                metadata["abstractNote"] = abstract_div.get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'keywords'})
            if keywords_meta and keywords_meta.get('content'):
                # Keywords are typically comma-separated
                metadata["tags"] = [kw.strip() for kw in keywords_meta['content'].split(",")]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from PLOS {url}: {e}")
            return None
