"""
taylorfrancis_extractor.py

A domain-specific extractor for Taylor and Francis (taylorfrancis.com) articles.
This extractor understands the specific structure of TaylorFrancis pages
and extracts metadata like abstracts and keywords.
"""

import json
from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class TaylorFrancisExtractor(BaseExtractor):
    """
    Extracts metadata from Taylor and Francis (taylorfrancis.com) article pages.
    Taylor and Francis has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the URL is from taylorfrancis.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from TaylorFrancis
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "taylorfrancis.com" not in domain.lower() and "taylorfrancis.com" not in url.lower():
            return False
            
        try:
            soup = content
            has_book_content_abstract = bool(soup.find("div", class_="book-content"))
            has_jsonld_keywords = False
            if soup.find("script", type='application/ld+json'):
                try:
                    ld_json = json.loads(soup.find("script", type='application/ld+json').decode_contents())
                    has_jsonld_keywords = 'genre' in ld_json
                except Exception:
                    pass
            
            return has_book_content_abstract or has_jsonld_keywords
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from TaylorFrancis article pages.
        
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
            
            if "abstractNote" not in metadata_result or not metadata_result["abstractNote"]:
                book_content = soup.find("div", class_="book-content")
                if book_content:
                    metadata_result["abstractNote"] = book_content.get_text(strip=True)
            
            if "tags" not in metadata_result or not metadata_result["tags"]:
                jsonld_script = soup.find("script", type='application/ld+json')
                if jsonld_script:
                    try:
                        ld_json = json.loads(jsonld_script.decode_contents())
                        if 'genre' in ld_json:
                            metadata_result["tags"] = ld_json['genre'].split(",")
                    except Exception:
                        pass
            
            return metadata_result
        except Exception as e:
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from taylorfrancis.com {url}: {e}")
            return None
