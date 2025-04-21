"""
jstor_enricher.py

Enriches metadata using JSTOR data, fetched directly from JSTOR pages.
This enricher is particularly useful for academic articles hosted on JSTOR.
"""

import re
from typing import Any, Dict, Optional

from ..base_enricher import BaseEnricher


class JSTOREnricher(BaseEnricher):
    """
    Enriches metadata for JSTOR articles by extracting information
    from the JSTOR access-delivery-service API.
    """
    
    def __init__(self):
        """
        Initialize the JSTOR enricher.
        """
        super().__init__()
        self.base_url = "https://www.jstor.org/access-delivery-service/get-turnaway-data/"
        
    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        JSTOR enrichment requires a jstor.org domain and an accessible URL.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        if metadata and "domain" in metadata and metadata["domain"] == "jstor.org":
            return True
            
        # Also check the URL directly if domain isn't specified
        if metadata and "link" in metadata and isinstance(metadata["link"], str):
            has_jstor = "jstor.org" in metadata["link"]
            return has_jstor
            
        return False
    
    def _extract_identifiers(self, metadata: Dict[str, Any]) -> Optional[str]:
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
    
    async def _fetch_source_data(self, jstor_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch data from JSTOR for the given ID.
        
        Args:
            jstor_id: The JSTOR ID to fetch data for
            
        Returns:
            Optional[Dict[str, Any]]: The JSTOR data or None
        """
        url = f"{self.base_url}{jstor_id}"
        data = await self._fetch_data(url)
        
        if data:
            return {
                **data.get('contentData', {}),
                **data.get('appendixData', {}),
                'jstorId': jstor_id
            }
        
        return None
    
    def _transform_to_metadata(self, jstor_data: Dict[str, Any]) -> Dict[str, Any]:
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
        if jstor_data.get('contentPageRange'):
            metadata['pages'] = jstor_data['contentPageRange']
            match = re.search(r"(\d+)-(\d+)",jstor_data['contentPageRange'])
            if match:
                metadata['start_page'] = match.group(1)
                metadata['end_page'] = match.group(2)

        # Extract page count
        metadata['numPages'] = jstor_data.get('contentPageCount')
        
        # Set item type
        metadata['itemType'] = 'journalArticle'
        
        return metadata
