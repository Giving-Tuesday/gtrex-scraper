"""
sciencedirect_extractor.py

A domain-specific extractor for ScienceDirect articles.
This extractor understands the specific structure of ScienceDirect pages
and extracts metadata from their JSON state object.
"""

import json
import re
from typing import Dict, Any, List, Optional
from bs4 import Comment

from ..base_extractor import BaseExtractor
from ...utils.utils import find_largest_json_dict

class ScienceDirectExtractor(BaseExtractor):
    """
    Extracts metadata from ScienceDirect article pages.
    ScienceDirect uses a __PRELOADED_STATE__ variable in a script tag
    that contains detailed metadata about the article.
    """
    def _find_preloaded_state(self, soup):
        """Find the __PRELOADED_STATE__ data in either script or comment."""
        # Try script first
        script = soup.find("script", string=re.compile(r'window.__PRELOADED_STATE__ = \{"'))
        if script and script.string:
            return find_largest_json_dict(script.string)
        
        # Try comment if script not found
        comment = soup.find(string=lambda text: isinstance(text, Comment) and "window.__PRELOADED_STATE__" in text)
        if comment:
            return find_largest_json_dict(comment)
        
        return None
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from ScienceDirect and the content contains
        the __PRELOADED_STATE__ script.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from ScienceDirect
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "sciencedirect.com" not in domain.lower() and "sciencedirect.com" not in url.lower():
            return False
            
        try:
            soup = content
            json_data = self._find_preloaded_state(soup)
            return bool(json_data)
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from ScienceDirect article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
            
            # Find the data in either script or comment
            json_data = self._find_preloaded_state(soup)
            if not json_data:
                return None
            
            # Parse and transform the data
            data = json.loads(json_data)
            return self._transform_sciencedirect_data(data)
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from ScienceDirect {url}: {e}")
            return None
    
    def _transform_sciencedirect_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform ScienceDirect data to metadata dictionary.
        
        Args:
            data: The ScienceDirect data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        article = data.get("article", {})
        authors_data = data.get("authors", {}).get("content", [])
        abstract_parts = data.get("abstracts", {}).get("content", [])
        combined_items = data.get("combinedContentItems", {})
        
        # Extract title
        title_content = article.get("title", {}).get("content", [])
        title = next((i.get("_") for i in title_content if i.get("#name") == "title"), None)
        metadata["title"] = title
        
        # Extract abstract
        metadata["abstractNote"] = self._extract_abstract(abstract_parts)
        
        # Extract authors
        metadata["creators"] = self._extract_authors(authors_data)
        
        # Extract keywords/tags
        metadata["tags"] = self._extract_keywords(combined_items)
        
        # Extract DOI
        metadata["doi"] = article.get("doi")
        
        # Extract URL
        metadata["url"] = f'https://doi.org/{article.get("doi")}' if article.get("doi") else None
        
        # Extract publication info
        metadata["publicationTitle"] = article.get("srctitle")
        metadata["volume"] = article.get("vol-first")
        metadata["issue"] = article.get("iss-first")
        metadata["start_page"] = article.get("first-fp")
        metadata["end_page"] = article.get("last-lp")
        
        # Extract language
        metadata["language"] = article.get("language", "en")
        
        # Extract item type
        document_type_to_itemType = {
            "Research article": "journalArticle",
            "Review article": "journalArticle",
            "Short communication": "journalArticle",
            "Chapter": "bookSection",
            "Case report": "journalArticle",
            "Editorial": "journalArticle",
            "Letter to the editor": "journalArticle",
            "Conference abstract": "conferencePaper",
            "Data article": "dataset"
        }
        raw_type = article.get("documentTypeLabel", "").strip()
        metadata["itemType"] = document_type_to_itemType.get(raw_type, "journalArticle")
        
        # Extract publisher
        publisher = (
            article.get("publication-content", {}).get("imprintPublisher", {}).get("displayName")
            or article.get("publication-content", {}).get("publisherName")
        )
        metadata["publisher"] = publisher
        
        # Extract dates
        dates = article.get("dates", {})
        metadata["date"] = dates.get("Publication date")
        metadata["date_published_online"] = dates.get("Available online")
        
        # Extract ISSN
        metadata["ISSN_electronic"] = article.get("issn-primary-formatted")
        
        return metadata
    
    def _extract_authors(self, authors_data: List) -> List[Dict[str, str]]:
        """
        Extract authors from ScienceDirect authors data.
        
        Args:
            authors_data: The authors data from ScienceDirect
            
        Returns:
            List[Dict[str, str]]: A list of author dictionaries
        """
        creators = []
        
        for group in authors_data:
            for el in group.get("$$", []):
                if el.get("#name") == "author":
                    first = last = ""
                    for detail in el.get("$$", []):
                        if detail.get("#name") == "given-name":
                            first = detail.get("_", "")
                        elif detail.get("#name") == "surname":
                            last = detail.get("_", "")
                    creators.append({
                        "firstName": first,
                        "lastName": last,
                        "creatorType": "author"
                    })
        
        return creators
    
    def _extract_abstract(self, abstract_parts: List) -> Optional[str]:
        """
        Extract abstract from ScienceDirect abstract parts.
        
        Args:
            abstract_parts: The abstract parts from ScienceDirect
            
        Returns:
            Optional[str]: The abstract text or None
        """
        if not abstract_parts:
            return None

        def extract_text_recursive(node):
            if isinstance(node, dict):
                if "_name" in node and node["_name"] == "__text__" and "_" in node:
                    return node["_"]
                if "_" in node:
                    return node["_"]
                if "$$" in node:
                    return " ".join(extract_text_recursive(child) for child in node["$$"])
            elif isinstance(node, list):
                return " ".join(extract_text_recursive(child) for child in node)
            return ""

        # Only keep the 'author' class (skip 'author-highlights')
        for section in abstract_parts:
            if section.get("$", {}).get("class") == "author":
                return " ".join(
                    extract_text_recursive(block)
                    for block in section.get("$$", [])
                    if isinstance(block, dict)
                ).strip()

        return None
    
    def _extract_keywords(self, combined_items: Dict[str, Any]) -> List[Dict[str, str]]:
        """
        Extract keywords from ScienceDirect combined items.
        
        Args:
            combined_items: The combined items from ScienceDirect
            
        Returns:
            List[Dict[str, str]]: A list of keyword dictionaries
        """
        tags = []

        for section in combined_items.get("content", []):
            if section.get("#name") == "keywords":
                nested_keywords = section.get("$$", [])
                for kw_block in nested_keywords:
                    if kw_block.get("#name") == "keywords":
                        for kw_item in kw_block.get("$$", []):
                            if kw_item.get("#name") == "keyword":
                                for part in kw_item.get("$$", []):
                                    if part.get("#name") == "text" and "_" in part:
                                        tags.append({"tag": part["_"], "type": 1})
        return tags
