"""
jstor_enricher.py

Enriches metadata using JSTOR data, fetched directly from JSTOR pages.
This enricher is particularly useful for academic articles hosted on JSTOR.
"""

import re
import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional

from curl_cffi import requests as curl_requests

from gtrex_scraper.utils.utils import is_empty_or_nan

from .base_enricher import BaseEnricher

class JstorEnricher(BaseEnricher):
    """
    Enriches metadata for JSTOR articles by extracting information
    from the JSTOR access-delivery-service API.
    """
    
    def __init__(self):
        """
        Initialize the JSTOR enricher.
        """
        self.headers = {
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }
        self.enrichment_stats = {
            'total_enriched': 0,
            'fields_enriched': {}
        }
    
    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        JSTOR enrichment requires a jstor.org domain and an accessible URL.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        # Check if the metadata has a URL from JSTOR
        if metadata and "domain" in metadata and metadata["domain"] == "jstor.org":
            return True
            
        # Also check the URL directly if domain isn't specified
        if metadata and "link" in metadata and isinstance(metadata["link"], str):
            return "jstor.org" in metadata["link"]
            
        return False
    
    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Enrich metadata using JSTOR data.
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        try:
            # Extract the JSTOR ID from the URL
            jstor_id = self._extract_jstor_id(metadata)
            if not jstor_id:
                return None
                
            # Fetch data from JSTOR
            jstor_data = await self._fetch_jstor_data(jstor_id)
            if not jstor_data:
                return None
                
            # Transform JSTOR data to standard format
            jstor_metadata = self._transform_jstor_to_metadata(jstor_data)
            
            # Merge with original metadata
            enriched_metadata = self._merge_metadata(metadata, jstor_metadata)
            
            # Track statistics
            self._update_stats(metadata, enriched_metadata)
            
            return enriched_metadata
        except Exception as e:
            print(f"Error enriching metadata with JSTOR: {e}")
            return None
    
    def _extract_jstor_id(self, metadata: Dict[str, Any]) -> Optional[str]:
        """
        Extract the JSTOR ID from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            Optional[str]: The JSTOR ID or None
        """
        # Try to get it from the link
        link = metadata.get("link") or metadata.get("url")
        if not link or not isinstance(link, str):
            return None
            
        # Extract JSTOR ID using regex
        match = re.search((r'/stable/(?:10\.2307/)?(\d+)$'), link)
        if match:
            return match.group(1)
            
        return None
    
    async def _fetch_jstor_data(self, jstor_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch data from JSTOR for the given ID.
        
        Args:
            jstor_id: The JSTOR ID to fetch data for
            
        Returns:
            Optional[Dict[str, Any]]: The JSTOR data or None
        """
        url = f"https://www.jstor.org/access-delivery-service/get-turnaway-data/{jstor_id}"
        
        # Use ThreadPoolExecutor for synchronous curl request
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = await asyncio.get_event_loop().run_in_executor(
                executor, 
                lambda: self._make_curl_request(url)
            )
        
        if response and response.status_code == 200:
            try:
                data = response.json()
                # Combine content and appendix data
                return {
                    **data.get('contentData', {}),
                    **data.get('appendixData', {}),
                    'jstorId': jstor_id
                }
            except Exception as e:
                print(f"Error parsing JSTOR response: {e}")
                
        return None
    
    def _make_curl_request(self, url: str):
        """
        Make a curl request to the specified URL.
        
        Args:
            url: The URL to request
            
        Returns:
            Response object or None
        """
        try:
            return curl_requests.get(url, headers=self.headers)
        except Exception as e:
            print(f"Error making curl request to {url}: {e}")
            return None
    
    def _transform_jstor_to_metadata(self, jstor_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform JSTOR data to standard metadata format.
        
        Args:
            jstor_data: The JSTOR data
            
        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
        metadata = {}
        
        # Extract abstract by concatenating abstract paragraphs
        abstract = ''
        sections = jstor_data.get('sections', [])
        for sec in sections:
            if isinstance(sec, dict) and sec.get('heading') == 'Abstract':
                abstract = ' '.join(sec.get('paragraphs', []))
        
        if abstract:
            metadata['abstractNote'] = abstract
        
        # Extract volume and issue from content source
        content_source = jstor_data.get('contentSource', '')
        if content_source:
            match = re.search(r'Vol\. (\d+), No\. ([\d/]+)', content_source)
            if match:
                metadata['volume'] = match.group(1)
                metadata['issue'] = match.group(2)
        
        # Extract DOI using JSTOR ID
        jstor_id = jstor_data.get('jstorId')
        if jstor_id and jstor_data.get('contentCrossrefRegistered', False):
            metadata['doi'] = f"10.2307/{jstor_id}"
        
        # Extract date
        content_year = jstor_data.get('contentYear')
        if content_year:
            # Convert to ISO date format
            try:
                metadata['date'] = f"{int(content_year)}-01-01"
            except (ValueError, TypeError):
                pass
        
        # Extract creators
        content_authors = jstor_data.get('contentAuthors', [])
        if content_authors:
            creators = []
            for name in content_authors:
                if not isinstance(name, str):
                    continue
                    
                # Split author name into first and last name
                parts = name.strip().split()
                if parts:
                    creator = {
                        'firstName': ' '.join(parts[:-1]),
                        'lastName': parts[-1],
                        'creatorType': 'author'
                    }
                    creators.append(creator)
                    
            if creators:
                metadata['creators'] = creators
        
        # Extract publication title
        metadata['publicationTitle'] = jstor_data.get('contentJournalName')
        
        # Extract publisher
        metadata['publisher'] = jstor_data.get('contentPublisherName')
        
        # Extract ISSN
        metadata['ISSN'] = jstor_data.get('contentIssn')
        
        # Extract page range
        metadata['pages'] = jstor_data.get('contentPageRange')
        
        # Extract page count
        metadata['numPages'] = jstor_data.get('contentPageCount')
        
        # Set item type
        metadata['itemType'] = 'journalArticle'
        
        return metadata
    
    def _merge_metadata(self, base_metadata: Dict[str, Any], new_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.
        
        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from JSTOR
            
        Returns:
            Dict[str, Any]: The merged metadata dictionary
        """
        merged = dict(base_metadata)  # Make a copy
        
        # Process each field in the new metadata
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                    continue
            
                
            # Add the new value if the field doesn't exist in the base metadata or is empty
            if key not in merged or is_empty_or_nan(merged[key]):
                merged[key] = value
        
        return merged
    
    def _update_stats(self, original_metadata: Dict[str, Any], enriched_metadata: Dict[str, Any]) -> None:
        """
        Update enrichment statistics based on what was enriched.
        
        Args:
            original_metadata: The original metadata before enrichment
            enriched_metadata: The metadata after enrichment
        """
        enriched_fields = 0
        field_counts = {}
        
        # Check each field to see if it was enriched
        for key, value in enriched_metadata.items():
            if key not in original_metadata or not original_metadata[key]:
                if value:
                    enriched_fields += 1
                    field_counts[key] = field_counts.get(key, 0) + 1
                    
        # Update the statistics
        self.enrichment_stats['total_enriched'] += enriched_fields
        for key, count in field_counts.items():
            self.enrichment_stats['fields_enriched'][key] = self.enrichment_stats['fields_enriched'].get(key, 0) + count
