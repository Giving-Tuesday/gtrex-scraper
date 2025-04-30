"""
datalayer_extractor.py

Extracts metadata from window.dataLayer script tags in HTML.
These are commonly used in websites with Google Tag Manager and may contain
structured metadata about the content.
"""

import json
import re
from typing import Any

from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..utils import find_largest_json_dict
from .base_extractor import BaseExtractor, handle_extractor_exceptions


class DataLayerExtractor(BaseExtractor):
    """
    Extracts metadata from window.dataLayer script tags in HTML content.
    Particularly useful for sites that use Google Tag Manager and embed structured metadata.
    """
    IO_BOUND = False
    DATALAYER_PATTERN = re.compile(r"window.dataLayer|dataLayer.push\(\{\"")
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content contains a script tag with window.dataLayer.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        try:
                
            # Check if there's a script tag with window.dataLayer in the content
            script = soup.find("script", string=self.DATALAYER_PATTERN)
            if script:
                try:
                    json.loads(find_largest_json_dict(script.decode_contents()))
                    return True
                except (json.JSONDecodeError, Exception):
                    return False
            return False
        except Exception:
            return False

    @handle_extractor_exceptions
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from window.dataLayer script tags.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"NoContentError": "No HTML content available"}]
            )
            
        # Find the script tag with window.dataLayer
        script = soup.find("script", string=self.DATALAYER_PATTERN)
        
        if not script:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"NoDataLayerError": "No dataLayer script found"}]
            )
            
        try:
            # Extract and parse dataLayer data
            data = json.loads(find_largest_json_dict(script.decode_contents()))
            
            # Check if we have valid content data
            if not data:
                return self.create_response(
                    fetcher_response=fetcher_response,
                    errors=[{"EmptyDataError": "No valid data in dataLayer"}]
                )
                
            # Transform the data to metadata
            metadata = self._transform_datalayer_to_metadata(data)
            return self.create_response(fetcher_response=fetcher_response, metadata=metadata)
        except json.JSONDecodeError as e:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"JSONDecodeError": f"Error parsing dataLayer JSON: {str(e)}"}]
            )
    
    def _transform_datalayer_to_metadata(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Transform dataLayer data to metadata dictionary.
        Supports both original format and new journal article format.
        
        Args:
            data: The dataLayer data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Check for new format (article/journal pattern)
        if 'article' in data and 'journal' in data:
            # Extract DOI from article section
            if 'article_doi' in data['article']:
                metadata['doi'] = data['article']['article_doi']
                
            # Extract title
            if 'article_name' in data['article']:
                metadata['title'] = data['article']['article_name']
                
            # Extract journal information
            if 'journal_name' in data['journal']:
                metadata['publicationTitle'] = data['journal']['journal_name']
                
            # Process ISSN information (format: 'eissn;pissn')
            if 'journal_eissn_pissn' in data['journal']:
                issn_values = data['journal']['journal_eissn_pissn'].split(';')
                if len(issn_values) >= 1 and issn_values[0]:
                    metadata['ISSN_electronic'] = issn_values[0]
                if len(issn_values) >= 2 and issn_values[1]:
                    metadata['ISSN_print'] = issn_values[1]
                    
            # Process issue/volume information (format: 'volume;issue;date')
            if 'issue_vol_no_date' in data['journal']:
                issue_data = data['journal']['issue_vol_no_date'].split(';')
                if len(issue_data) >= 1 and issue_data[0]:
                    metadata['volume'] = issue_data[0]
                if len(issue_data) >= 2 and issue_data[1]:
                    metadata['issue'] = issue_data[1]
                if len(issue_data) >= 3 and issue_data[2]:
                    metadata['date'] = issue_data[2]
        
        # Original format processing
        else:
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
                metadata['publicationTitle'] = data['Journal Title']
            
            # Extract tags/keywords
            if 'kwrd' in data:
                metadata['tags'] = data['kwrd']
        
        return metadata
