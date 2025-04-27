"""
jstor_enricher.py

Enriches metadata using JSTOR data, fetched directly from JSTOR pages.
This enricher is particularly useful for academic articles hosted on JSTOR.
"""

import re
from typing import Any

from gtrex_scraper.core.priorities import PRIORITY_JSTOR

from ..base_enricher import BaseEnricher


class JSTOREnricher(BaseEnricher):
    """
    Enriches metadata for JSTOR articles by extracting information
    from the JSTOR access-delivery-service API.
    """
    PRIORITY = PRIORITY_JSTOR
    BASE_URL = "https://www.jstor.org/access-delivery-service/get-turnaway-data/"
    MAX_BATCH_SIZE = 1  # JSTOR API only supports one ID at a time
    
    def __init__(self):
        """
        Initialize the JSTOR enricher.
        """
        super().__init__()
        
    def can_enrich(self, metadata: dict[str, Any]) -> bool:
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
    
    def _extract_identifiers(self, metadata: dict[str, Any]) -> list[str]:
        """
        Extract the JSTOR ID from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            List[str]: List containing the JSTOR ID or empty list
        """
        # Try to get it from the link
        link = metadata.get("link") or metadata.get("url")
        if not link or not isinstance(link, str):
            return []
            
        # Extract JSTOR ID using regex
        match = re.search((r'/stable/(?:10\.2307/)?(\d+)$'), link)
        if match:
            return [match.group(1)]
            
        return []
    
    def _build_api_url(self, jstor_ids: list[str]) -> str:
        """
        Build the JSTOR API URL for the given IDs.
        
        Args:
            jstor_ids: List of JSTOR IDs to include in the URL
            
        Returns:
            str: The complete URL for the API request
        """
        # JSTOR API only supports one ID at a time
        # We'll use the first ID in the list
        if not jstor_ids:
            return ""
            
        return f"{self.BASE_URL}{jstor_ids[0]}"
    
    def _parse_api_response(self, response: Any) -> list[dict[str, Any]]:
        """
        Parse the JSTOR API response into a list of items.
        
        Args:
            response: The API response data
            
        Returns:
            List[Dict[str, Any]]: List containing the processed response or empty list
        """
        if not response:
            return []
            
        # Process the response to combine relevant data
        processed_data = {
            **response.get('contentData', {}),
            **response.get('appendixData', {}),
            'jstorId': response.get('jstorId', '')
        }
        
        return [processed_data] if processed_data else []
    
    def _extract_id_from_item(self, item: dict[str, Any]) -> str | None:
        """
        Extract JSTOR ID from a data item.
        
        Args:
            item: JSTOR data item
            
        Returns:
            Optional[str]: The extracted JSTOR ID or None
        """
        return item.get('jstorId')
    
    async def fetch_data(self, identifiers, use_cache=True):
        """
        Fetch data for the given JSTOR IDs.
        
        JSTOR can only process one request at a time, so we handle each ID sequentially.
        
        Args:
            identifiers: Single JSTOR ID or list of JSTOR IDs
            use_cache: Whether to check the cache before fetching
            
        Returns:
            List[Dict[str, Any]]: List of data items from the source
        """
        return await self._sequential_fetch_data(identifiers, use_cache, delay=0.5, use_proxy=True)
        
    def _transform_to_metadata(self, api_data: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Transform JSTOR data to standard metadata format.
        
        Args:
            api_data: The data from the JSTOR API
            
        Returns:
            Dict[str, Any]: The transformed metadata
        """
        if not api_data or len(api_data) == 0:
            return {}
            
        # Use the first result
        jstor_data = api_data[0]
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
