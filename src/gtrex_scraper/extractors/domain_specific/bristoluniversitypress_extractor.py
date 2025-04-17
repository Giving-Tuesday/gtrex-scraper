"""
bristoluniversitypress_extractor.py

A domain-specific extractor for Bristol University Press Digital (bristoluniversitypressdigital.com) articles.
This extractor understands the specific structure of Bristol University Press pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Set
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class BristolUniversityPressExtractor(BaseExtractor):
    """
    Extracts metadata from Bristol University Press Digital (bristoluniversitypressdigital.com) article pages.
    Bristol University Press has specific HTML structure for keywords which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from bristoluniversitypressdigital.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from bristoluniversitypressdigital.com
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "bristoluniversitypressdigital.com" not in domain.lower() and "bristoluniversitypressdigital.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements - keywords
            has_keywords = bool(soup.find_all("keyword"))
            
            # Check for common abstract sections
            has_abstract = bool(
                soup.find("div", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find("section", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find(id=lambda i: i and 'abstract' in i.lower()) or
                soup.find("meta", {"name": "description"})
            )
            
            return has_keywords or has_abstract
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Bristol University Press Digital article pages.
        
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
            
            # Extract abstract - try various selectors commonly used for abstracts
            abstract = None
            
            # Try common abstract containers
            abstract_element = (
                soup.find("div", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find("section", class_=lambda c: c and 'abstract' in c.lower()) or
                soup.find(id=lambda i: i and 'abstract' in i.lower())
            )
            
            if abstract_element:
                # If we found an abstract container, extract the text
                abstract = abstract_element.get_text(strip=True)
            else:
                # Try meta description as fallback
                description_meta = soup.find("meta", {"name": "description"})
                if description_meta and 'content' in description_meta.attrs:
                    abstract = description_meta['content']
            
            if abstract:
                extracted_metadata["abstractNote"] = abstract
            
            # Extract keywords - using set to remove duplicates
            keyword_tags = soup.find_all("keyword")
            if keyword_tags:
                # Using a set comprehension to ensure unique keywords
                keywords: Set[str] = {
                    kw.string for kw in keyword_tags 
                    if kw.string and isinstance(kw.string, str)
                }
                extracted_metadata["tags"] = list(keywords)
            
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from bristoluniversitypressdigital.com {url}: {e}")
            return None
