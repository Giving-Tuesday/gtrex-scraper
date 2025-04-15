"""
adobe_digital_data_extractor.py

Extracts metadata from Adobe Digital Data script tags in HTML.
Adobe Digital Data is often found in <script id="adobeDigitalData"> tags and contains
structured metadata about articles and content.
"""

import json
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from .base_extractor import BaseExtractor
from ..utils.utils import find_largest_json_dict

class AdobeDigitalDataExtractor(BaseExtractor):
    """
    Extracts metadata from Adobe Digital Data script tags in HTML content.
    Particularly useful for sites that use Adobe Analytics and embed structured metadata.
    """
    
    def can_extract(self, url: str, content: Any) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content contains a script tag with ID "adobeDigitalData".
        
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
                
            # Check if there's an Adobe Digital Data script tag in the content
            script = soup.select_one("#adobeDigitalData")
            return bool(script)
        except Exception:
            return False

    def extract(self, url: str, content: Any) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Adobe Digital Data script tags.
        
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
                
            # Find the Adobe Digital Data script tag
            script = soup.select_one("#adobeDigitalData")
            
            if not script:
                return None
                
            try:
                # Extract and parse Adobe Digital Data
                script_content = script.decode_contents()
                data = json.loads(find_largest_json_dict(script_content))
                
                # Check if we have valid content data
                if not data or 'content' not in data:
                    return None
                    
                # Transform the data to metadata
                return self._transform_adobe_data_to_metadata(data)
            except (json.JSONDecodeError, Exception) as e:
                print(f"Error parsing Adobe Digital Data JSON: {e}")
                return None
            
        except Exception as e:
            # If extraction fails, return None
            print(f"Error extracting Adobe Digital Data metadata from {url}: {e}")
            return None
    
    def _transform_adobe_data_to_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform Adobe Digital Data to metadata dictionary.
        
        Args:
            data: The Adobe Digital Data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Extract content sections if they exist
        content = data.get('content', {})
        item = content.get('item', {})
        group = content.get('group', {})
        series = content.get('series', {})
        
        # Extract basic fields from item
        metadata['title'] = item.get('title')
        metadata['doi'] = item.get('doi')
        metadata['abstractNote'] = item.get('description')  # Not in example but might exist
        metadata['date'] = item.get('published-date')
        metadata['url'] = f"https://doi.org/{item.get('doi')}" if item.get('doi') else None
        
        # Extract access information if available
        metadata['access'] = item.get('access')
        
        # Extract journal/publication info from series and group
        metadata['publicationTitle'] = series.get('title')
        metadata['publisher'] = series.get('publisher')
        metadata['volume'] = group.get('volume')
        metadata['issue'] = group.get('issue')
        
        # Extract language
        metadata['language'] = item.get('language', 'en')
        
        # Extract itemType - use the type directly from content.item.type
        metadata['itemType'] = item.get('type')
        
        # If no itemType is found, fall back to the mapping
        if not metadata['itemType']:
            item_type = item.get('type', '').lower()
            type_mapping = {
                'article': 'journalArticle',
                'journal': 'journalArticle',
                'book': 'book',
                'chapter': 'bookSection',
                'conference': 'conferencePaper',
                'thesis': 'thesis',
                'report': 'report',
                'dataset': 'dataset'
            }
            metadata['itemType'] = type_mapping.get(item_type, 'journalArticle')  # Default to journalArticle
            
        # Extract ISSN electronic
        metadata['ISSN_electronic'] = series.get('eissn')
        
        # Extract topics/keywords as tags
        if 'topics' in item:
            metadata['tags'] = self._extract_topics(item.get('topics', []))
        
        # Extract creators (not in the example but might exist in other cases)
        metadata['creators'] = self._extract_creators(data)
        
        return metadata
    
    def _extract_topics(self, topics: List[Dict[str, Any]]) -> List[str]:
        """
        Extract topics from Adobe Digital Data.
        
        Args:
            topics: The topics data from Adobe Digital Data
            
        Returns:
            List[str]: A list of topic strings
        """
        tags = []
        
        for topic in topics:
            if isinstance(topic, dict) and 'topicLabel' in topic:
                tags.append(topic['topicLabel'])
                
        return tags
    
    def _extract_creators(self, data: Dict[str, Any]) -> List[Dict[str, str]]:
        """
        Extract creators from Adobe Digital Data.
        This is a placeholder method as the example data doesn't show authors,
        but they might exist in other instances of Adobe Digital Data.
        
        Args:
            data: The Adobe Digital Data
            
        Returns:
            List[Dict[str, str]]: A list of creator dictionaries
        """
        creators = []
        
        # Example of how to extract creators if they exist in a format like:
        # data.content.item.authors = [{name: "John Smith"}, {name: "Jane Doe"}]
        authors = data.get('content', {}).get('item', {}).get('authors', [])
        
        if isinstance(authors, list):
            for author in authors:
                if isinstance(author, dict):
                    # Try to get name
                    name = author.get('name', '')
                    
                    if name:
                        creator = {"firstName": "", "lastName": "", "creatorType": "author"}
                        
                        # Try to parse from name
                        if ',' in name:
                            # Try "Last, First" format
                            parts = name.split(',', 1)
                            creator['lastName'] = parts[0].strip()
                            creator['firstName'] = parts[1].strip() if len(parts) > 1 else ""
                        else:
                            # Try "First Last" format
                            parts = name.split()
                            if len(parts) > 1:
                                creator['firstName'] = ' '.join(parts[:-1])
                                creator['lastName'] = parts[-1]
                            else:
                                creator['lastName'] = name
                        
                        creators.append(creator)
        
        return creators
