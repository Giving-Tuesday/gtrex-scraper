"""
degruyter_extractor.py

A domain-specific extractor for De Gruyter (degruyter.com) articles and books.
This extractor understands the specific structure of De Gruyter pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class DeGruyterExtractor(BaseExtractor):
    """
    Extracts metadata from De Gruyter (degruyter.com) article and book pages.
    De Gruyter has specific HTML structure for abstracts and keywords which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from degruyter.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from degruyter.com
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "degruyter.com" not in domain.lower() and "degruyter.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_about_book = bool(soup.find("h3", string='About this book'))
            has_keywords = bool(soup.find("meta", {'name': 'citation_keywords'}))
            
            return has_about_book or has_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from De Gruyter pages.
        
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
            
            # Extract abstract - look for "About this book" section
            about_book_heading = soup.find("h3", string='About this book')
            if about_book_heading and about_book_heading.parent:
                extracted_metadata["abstractNote"] = about_book_heading.parent.get_text(strip=True)
            
            # Extract keywords from citation_keywords meta tag
            keywords_meta = soup.find("meta", {'name': 'citation_keywords'})
            if keywords_meta and 'content' in keywords_meta.attrs:
                # Split by "; " as specified in the reference
                extracted_metadata["tags"] = keywords_meta['content'].split('; ')
            
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from degruyter.com {url}: {e}")
            return None
