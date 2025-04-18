"""
datalayer_extractor.py

Extracts metadata from window.dataLayer script tags in HTML.
These are commonly used in websites with Google Tag Manager and may contain
structured metadata about the content.
"""

import json
import re
from typing import Any, Dict, Optional

from ..utils.utils import find_largest_json_dict
from .base_extractor import BaseExtractor


class DataLayerExtractor(BaseExtractor):
    """
    Extracts metadata from window.dataLayer script tags in HTML content.
    Particularly useful for sites that use Google Tag Manager and embed structured metadata.
    """
    DATALAYER_PATTERN = re.compile("window.dataLayer")
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content contains a script tag with window.dataLayer.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content:
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if there's a script tag with window.dataLayer in the content
            script = soup.find("script", string=self.DATALAYER_PATTERN)
            if script:
                try:
                    data = json.loads(find_largest_json_dict((script.decode_contents())))
                    return True
                except:
                    return False
            return False
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from window.dataLayer script tags.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Find the script tag with window.dataLayer
            script = soup.find("script", string=self.DATALAYER_PATTERN)
            
            if not script:
                return None
                
            try:
                # Extract and parse dataLayer data
                data = json.loads(find_largest_json_dict((script.decode_contents())))
                
                # Check if we have valid content data
                if not data:
                    return None
                    
                # Transform the data to metadata
                return self._transform_datalayer_to_metadata(data)
            except (json.JSONDecodeError, Exception) as e:
                print(f"Error parsing dataLayer JSON: {e}")
                return None
            
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting dataLayer metadata from {url}: {e}")
            return None
    
    def _transform_datalayer_to_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform dataLayer data to metadata dictionary.
        
        Args:
            data: The dataLayer data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Map fields based on the example provided
        if 'content' in data:
            content = data['content']
            
            # Extract DOI
            if 'chapter' in content and 'doi' in content['chapter']:
                metadata['doi'] = content['chapter']['doi']
            
            # Extract item type
            if 'type' in content:
                metadata['itemType'] = content['type']
            
            # Extract book information
            if 'book' in content:
                book = content['book']
                if 'title' in book:
                    metadata['publicationTitle'] = book['title']
                    metadata['bookTitle'] = book['title']
                if 'pisbn' in book:
                    metadata['ISBN'] = book['pisbn']
                    metadata['ISBN_print'] = book['pisbn']
                if 'eisbn' in book:
                    metadata['ISBN_electronic'] = book['eisbn']
            
            # Extract ISSN information if serial exists
            if 'serial' in content:
                serial = content['serial']
                if 'eissn' in serial:
                    metadata['ISSN_electronic'] = serial['eissn']
                if 'pissn' in serial:
                    metadata['ISSN_print'] = serial['pissn']
        
        # Fallback for DOI if not found in content.chapter.doi
        raw_doi = data.get('doi') or data.get('DOI')
        if raw_doi:
            metadata.setdefault('doi', re.sub(r'^(10\.\d+)-', r'\1/', raw_doi))

        
        # Extract publisher from imprint
        if 'imprint' in data:
            metadata['publisher'] = data['imprint']
        
        # Extract journal title
        if 'Journal Title' in data:
            metadata['journal'] = data['Journal Title']
        
        # Extract tags/keywords
        if 'kwrd' in data:
            metadata['tags'] = data['kwrd']
        
        return metadata
