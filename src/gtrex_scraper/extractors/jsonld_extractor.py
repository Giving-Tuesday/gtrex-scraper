"""
jsonld_extractor.py

Extracts metadata from JSON-LD script tags in HTML.
JSON-LD (JavaScript Object Notation for Linked Data) is a method of encoding
linked data using JSON, and is often found in <script type="application/ld+json"> tags.
"""

import json
import re
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from .base_extractor import BaseExtractor

class JsonLdExtractor(BaseExtractor):
    """
    Extracts metadata from JSON-LD script tags in HTML content.
    Particularly useful for pages that embed structured metadata.
    """
    
    def can_extract(self, url: str, content: Any) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content contains JSON-LD script tags.
        
        Args:
            url: The URL from which the content was fetched
            content: The content to analyze, typically HTML as a string
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content:
            return False
            
        try:
            # If content is already a BeautifulSoup object, use it directly
            if isinstance(content, BeautifulSoup):
                soup = content
            else:
                # Otherwise, parse the content as HTML
                soup = BeautifulSoup(content, 'html.parser')
                
            # Check if there are JSON-LD script tags in the content
            script_tags = soup.find_all("script", type="application/ld+json")
            return bool(script_tags)
        except Exception:
            return False

    def extract(self, url: str, content: Any) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from JSON-LD script tags.
        
        Args:
            url: The URL from which the content was fetched
            content: The HTML content to extract metadata from
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # If content is already a BeautifulSoup object, use it directly
            if isinstance(content, BeautifulSoup):
                soup = content
            else:
                # Otherwise, parse the content as HTML
                soup = BeautifulSoup(content, 'html.parser')
                
            # Find all JSON-LD script tags
            script_tags = soup.find_all("script", type="application/ld+json")
            
            if not script_tags:
                return None
                
            # Extract and parse JSON-LD data from all script tags
            for script in script_tags:
                if not script.string:
                    continue
                    
                try:
                    data = json.loads(script.string)
                    # If it's a list, get the first item
                    if isinstance(data, list) and data:
                        data = data[0]
                    
                    # If it has a mainEntity field, use that
                    if isinstance(data, dict) and 'mainEntity' in data:
                        data = data['mainEntity']
                        
                    # Only process if it's a scholarly article type
                    if isinstance(data, dict) and self._is_scholarly_content(data):
                        return self._transform_jsonld_to_metadata(data)
                except (json.JSONDecodeError, Exception):
                    continue
            
            return None
        except Exception as e:
            # If extraction fails, return None
            print(f"Error extracting JSON-LD metadata from {url}: {e}")
            return None
    
    def _is_scholarly_content(self, data: Dict[str, Any]) -> bool:
        """
        Check if the JSON-LD data represents scholarly content.
        
        Args:
            data: The JSON-LD data
            
        Returns:
            bool: True if the data represents scholarly content, False otherwise
        """
        # Check @type for common scholarly article types
        content_type = data.get('@type', '')
        if isinstance(content_type, str):
            scholarly_types = [
                'ScholarlyArticle', 'Article', 'TechArticle', 'MedicalScholarlyArticle',
                'Chapter', 'Book', 'Thesis', 'Report'
            ]
            return any(t.lower() in content_type.lower() for t in scholarly_types)
        return False
    
    def _transform_jsonld_to_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform JSON-LD data to metadata dictionary.
        
        Args:
            data: The JSON-LD data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Extract basic fields
        metadata['title'] = data.get('name') or data.get('headline')
        metadata['abstractNote'] = data.get('description')
        
        # Extract authors/creators
        metadata['creators'] = self._extract_creators(data.get('author', []))
        
        # Extract journal info
        if 'isPartOf' in data:
            is_part_of = data['isPartOf']
            if isinstance(is_part_of, dict):
                metadata['publicationTitle'] = is_part_of.get('name')
                metadata['volume'] = is_part_of.get('volumeNumber')
                metadata['issue'] = is_part_of.get('issueNumber')
                
                # Try to get ISSN
                if 'issn' in is_part_of:
                    metadata['issn'] = is_part_of['issn'][0] if isinstance(is_part_of['issn'], list) else is_part_of['issn']
        
        # Extract page info
        metadata['start_page'] = data.get('pageStart')
        metadata['end_page'] = data.get('pageEnd')
        
        # Extract date
        metadata['date'] = data.get('datePublished')
        
        # Extract DOI
        doi_url = data.get('url') or data.get('sameAs', '')
        if 'doi.org/' in doi_url:
            metadata['doi'] = doi_url.split('doi.org/')[-1]
        elif 'dx.doi.org/' in doi_url:
            metadata['doi'] = doi_url.split('dx.doi.org/')[-1]
        
        # Extract URL
        metadata['url'] = data.get('url')
        
        # Extract language
        metadata['language'] = data.get('inLanguage', 'en')
        
        # Extract publisher
        if 'publisher' in data:
            publisher = data['publisher']
            if isinstance(publisher, dict):
                metadata['publisher'] = publisher.get('name')
            else:
                metadata['publisher'] = publisher
        
        # Extract tags/keywords
        if 'keywords' in data:
            if isinstance(data['keywords'], list):
                metadata['tags'] = data['keywords']
            elif isinstance(data['keywords'], str):
                metadata['tags'] = [kw.strip() for kw in data['keywords'].split(',')]
        
        # Map @type to itemType
        type_mapping = {
            'ScholarlyArticle': 'journalArticle',
            'Article': 'magazineArticle',
            'TechArticle': 'report',
            'MedicalScholarlyArticle': 'journalArticle',
            'Chapter': 'bookSection',
            'Book': 'book',
            'Thesis': 'thesis',
            'Report': 'report'
        }
        
        # Get type and map it to itemType
        content_type = data.get('@type', 'ScholarlyArticle')
        if isinstance(content_type, str):
            for schema_type, zotero_type in type_mapping.items():
                if schema_type.lower() in content_type.lower():
                    metadata['itemType'] = zotero_type
                    break
            if 'itemType' not in metadata:
                metadata['itemType'] = 'journalArticle'  # Default type
        
        return metadata
    
    def _extract_creators(self, authors) -> List[Dict[str, str]]:
        """
        Extract creators from JSON-LD author data.
        
        Args:
            authors: The author data from JSON-LD
            
        Returns:
            List[Dict[str, str]]: A list of creator dictionaries
        """
        creators = []
        
        if not authors:
            return creators
            
        # Handle single author
        if isinstance(authors, dict):
            authors = [authors]
        
        # Handle list of authors
        if isinstance(authors, list):
            for author in authors:
                if not isinstance(author, dict):
                    continue
                    
                creator = {"firstName": "", "lastName": "", "creatorType": "author"}
                
                # Get name
                name = author.get('name', '')
                
                # Check if there are already given and family names
                if 'givenName' in author and 'familyName' in author:
                    creator['firstName'] = author['givenName']
                    creator['lastName'] = author['familyName']
                # Try to parse from name
                elif name:
                    # Try "Last, First" format
                    if ',' in name:
                        parts = name.split(',', 1)
                        creator['lastName'] = parts[0].strip()
                        creator['firstName'] = parts[1].strip() if len(parts) > 1 else ""
                    # Try "First Last" format
                    else:
                        parts = name.split()
                        if len(parts) > 1:
                            creator['firstName'] = ' '.join(parts[:-1])
                            creator['lastName'] = parts[-1]
                        else:
                            creator['lastName'] = name
                
                creators.append(creator)
        
        return creators
