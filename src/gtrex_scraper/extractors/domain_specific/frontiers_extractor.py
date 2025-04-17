"""
frontiers_extractor.py

A domain-specific extractor for Frontiers journals (frontiersin.org) articles.
This extractor understands the specific structure of Frontiers pages
and extracts metadata like abstracts and keywords.
"""

from typing import Dict, Any, List, Optional, Union
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor

class FrontiersExtractor(BaseExtractor):
    """
    Extracts metadata from Frontiers (frontiersin.org and journal.frontiersin.org) article pages.
    Frontiers has specific HTML structure for abstracts and keywords.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from frontiersin.org and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from frontiers
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "frontiersin.org" not in domain.lower() and "frontiersin.org" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            has_journal_structure = bool(soup.find("div", class_='JournalFullText') and 
                                        soup.find("div", class_='JournalAbstract'))
            
            has_keywords_meta = bool(soup.find('meta', {'name': 'keywords'}))
            
            return has_journal_structure or has_keywords_meta
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Frontiers article pages.
        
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
            journal_full_text = soup.find("div", class_='JournalFullText')
            if journal_full_text:
                journal_abstract = journal_full_text.find("div", class_='JournalAbstract')
                if journal_abstract and journal_abstract.find("p"):
                    metadata["abstractNote"] = journal_abstract.find("p").get_text(strip=True)
            
            # Extract keywords
            keywords_meta = soup.find('meta', {'name': 'keywords'})
            if keywords_meta and keywords_meta.get('content'):
                # Keywords are typically comma-separated
                metadata["tags"] = [kw.strip() for kw in keywords_meta['content'].split(",")]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from frontiersin.org {url}: {e}")
            return None
