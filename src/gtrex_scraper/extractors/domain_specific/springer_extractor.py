"""
springer_extractor.py

A domain-specific extractor for Springer (link.springer.com) articles.
This extractor understands the specific structure of Springer pages
and extracts metadata like abstracts and keywords.
"""

import re
import json
from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class SpringerExtractor(BaseExtractor):
    """
    Extracts metadata from Springer (link.springer.com) article pages.
    Springer has specific HTML structure and JavaScript data for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from link.springer.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from springer
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "link.springer.com" not in domain.lower() and "link.springer.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find(id='Abs1') or 
                        soup.find("section", {'data-title': 'About this book'}) or
                        soup.find("script", string=re.compile("window.dataLayer")))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Springer article pages.
        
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
            
            # Extract abstract - try different patterns since Springer has different layouts
            abstract_element = soup.find(id='Abs1')
            if abstract_element and abstract_element.parent:
                metadata["abstractNote"] = abstract_element.parent.get_text(strip=True)
            elif soup.find("section", {'data-title': 'About this book'}):
                metadata["abstractNote"] = soup.find("section", {'data-title': 'About this book'}).get_text(strip=True)
            
            # Extract keywords from dataLayer
            script = soup.find("script", string=re.compile("window.dataLayer"))
            if script:
                try:
                    # Extract the JSON data from the script
                    # The format is typically window.dataLayer = [...]; so we extract just the array
                    script_text = script.get_text(strip=True)
                    json_start = script_text.find('[')
                    json_end = script_text.rfind(']') + 1
                    
                    if json_start >= 0 and json_end > json_start:
                        json_data = script_text[json_start:json_end]
                        data_layer = json.loads(json_data)
                        
                        if data_layer and len(data_layer) > 0 and "Keywords" in data_layer[0]:
                            metadata["tags"] = data_layer[0]['Keywords'].split(", ")
                except Exception as e:
                    print(f"Error parsing dataLayer script in Springer page: {e}")
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from link.springer.com {url}: {e}")
            return None
