"""
researchgate_extractor.py

A domain-specific extractor for ResearchGate (researchgate.net) articles.
This extractor understands the specific structure of ResearchGate pages
and extracts metadata like abstracts.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class ResearchGateExtractor(BaseExtractor):
    """
    Extracts metadata from ResearchGate (researchgate.net) article pages.
    ResearchGate has specific HTML structure for abstracts.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from researchgate.net and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from ResearchGate
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "researchgate.net" not in domain.lower() and "researchgate.net" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find("div", itemprop="description"))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from ResearchGate article pages.
        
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
            description_div = soup.find("div", itemprop="description")
            if description_div:
                metadata["abstractNote"] = description_div.get_text(strip=True)
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from researchgate.net {url}: {e}")
            return None
