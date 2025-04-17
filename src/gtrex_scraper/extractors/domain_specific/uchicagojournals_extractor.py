"""
uchicagojournals_extractor.py

A domain-specific extractor for University of Chicago Journals (journals.uchicago.edu) articles.
This extractor understands the specific structure of UChicago Journals pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class UChicagoJournalsExtractor(BaseExtractor):
    """
    Extracts metadata from University of Chicago Journals (journals.uchicago.edu) article pages.
    UChicago Journals has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from journals.uchicago.edu and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from journals.uchicago.edu
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "journals.uchicago.edu" not in domain.lower() and "journals.uchicago.edu" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find("div", class_='abstractSection') or soup.find('meta', {'name': 'dc.Subject'}))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from University of Chicago Journals article pages.
        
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
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and 'content' in keywords_meta.attrs:
                # Split by "; " as specified in the reference
                extracted_metadata["tags"] = keywords_meta['content'].split('; ')
            
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from journals.uchicago.edu {url}: {e}")
            return None
