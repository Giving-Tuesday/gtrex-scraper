"""
guilfordjournals_extractor.py

A domain-specific extractor for Guilford Journals (guilfordjournals.com) articles.
This extractor understands the specific structure of Guilford Journals pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class GuilfordJournalsExtractor(BaseExtractor):
    """
    Extracts metadata from Guilford Journals (guilfordjournals.com) article pages.
    Guilford Journals has specific HTML structure for abstracts which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from guilfordjournals.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from guilfordjournals.com
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "guilfordjournals.com" not in domain.lower() and "guilfordjournals.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            return bool(soup.find("div", class_='abstractSection'))
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Guilford Journals article pages.
        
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
            
            # Try to extract keywords - not specified in the reference, but checking common patterns
            # Check for meta tags with keywords
            keywords_meta = soup.find('meta', {'name': 'keywords'}) or soup.find('meta', {'name': 'dc.Subject'})
            if keywords_meta and 'content' in keywords_meta.attrs:
                # Split by common delimiters: comma, semicolon
                if '; ' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split('; ')
                elif ';' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(';')
                elif ', ' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(', ')
                elif ',' in keywords_meta['content']:
                    extracted_metadata["tags"] = keywords_meta['content'].split(',')
                else:
                    extracted_metadata["tags"] = [keywords_meta['content']]
            
            # Check for keyword elements
            keywords_section = soup.find("div", class_='kwdSection') or soup.find("div", class_='keywords')
            if keywords_section:
                keywords = keywords_section.find_all("li") or keywords_section.find_all("a")
                if keywords:
                    extracted_metadata["tags"] = [kw.get_text(strip=True) for kw in keywords]
            
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from guilfordjournals.com {url}: {e}")
            return None
