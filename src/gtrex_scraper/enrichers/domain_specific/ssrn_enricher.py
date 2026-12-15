"""
ssrn_enricher.py

Enriches metadata using SSRN API data, fetched from the SSRN API.
This enricher is particularly useful for academic papers hosted on SSRN.
"""

import re
from typing import Any

import pandas as pd

from gtrex_scraper.core.priorities import PRIORITY_SSRN
from gtrex_scraper.utils import has_value, url_host_matches

from ..base_enricher import BaseEnricher


class SSRNEnricher(BaseEnricher):
    """
    Enriches metadata for SSRN papers by extracting information
    from the SSRN API.
    """
    PRIORITY = PRIORITY_SSRN
    BASE_URL = "https://api.ssrn.com/papers/v1/papers/"
    MAX_BATCH_SIZE = 1  # SSRN can only process one request at a time
    
    def __init__(self):
        """
        Initialize the SSRN enricher.
        """
        super().__init__()
        
    def can_enrich(self, metadata: dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        SSRN enrichment requires a papers.ssrn.com domain and an accessible URL.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        # Check if the metadata has a URL from SSRN
        if metadata and "domain" in metadata and metadata["domain"] == "papers.ssrn.com":
            return True
            
        # Also check the URL directly if domain isn't specified
        if metadata and "url" in metadata and isinstance(metadata["url"], str):
            return url_host_matches(metadata["url"], "papers.ssrn.com")
            
        return False
    
    def _extract_identifiers(self, metadata: dict[str, Any]) -> list[str]:
        """
        Extract the SSRN paper ID from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            List[str]: List containing the SSRN paper ID or empty list
        """
        ids = []
        
        # Extract from DOI
        if 'doi' in metadata and has_value(metadata['doi']):
            doi = metadata['doi']
            if isinstance(doi, str) and doi.startswith('10.2139/ssrn.'):
                ssrn_id = doi.replace('10.2139/ssrn.', '')
                ids.append(ssrn_id)
        
        # Extract from URL
        url = metadata.get("url")
        if isinstance(url, str):
            match = re.search(r"abstract[_]?id=(\d+)", url)
            if match:
                ids.append(match.group(1))
                
        return ids
    
    def _build_api_url(self, paper_ids: list[str]) -> str:
        """
        Build the SSRN API URL for the given paper IDs.
        
        Args:
            paper_ids: List of paper IDs to include in the URL
            
        Returns:
            str: The complete URL for the API request
        """
        # SSRN API only supports one paper ID at a time
        # We'll use the first ID in the list
        if not paper_ids:
            return ""
            
        return f"{self.BASE_URL}{paper_ids[0]}"
    
    def _parse_api_response(self, response: Any) -> list[dict[str, Any]]:
        """
        Parse the SSRN API response into a list of items.
        
        Args:
            response: The API response data
            
        Returns:
            List[Dict[str, Any]]: List containing the response or empty list
        """
        # SSRN API returns a single item, not a list
        return [response] if response else []
    
    def _extract_id_from_item(self, item: dict[str, Any]) -> str | None:
        """
        Extract paper ID from SSRN data item.
        
        Args:
            item: SSRN data item
            
        Returns:
            Optional[str]: The extracted paper ID or None
        """
        if item and "id" in item:
            return str(item["id"])
        return None
    
    async def fetch_data(self, identifiers, use_cache=True):
        """
        Fetch data for the given paper IDs.
        
        SSRN can only process one request at a time, so we handle each ID sequentially.
        
        Args:
            identifiers: Single paper ID or list of paper IDs
            use_cache: Whether to check the cache before fetching
            
        Returns:
            List[Dict[str, Any]]: List of data items from the source
        """
        return await self._sequential_fetch_data(identifiers, use_cache, delay=0.5, use_proxy=True)    
    
    def _transform_to_metadata(self, api_data: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Transform SSRN data to standard metadata format.
        
        Args:
            api_data: The data from the SSRN API
            
        Returns:
            Dict[str, Any]: The transformed metadata
        """
        if not api_data or len(api_data) == 0:
            return {}
            
        # Use the first result
        ssrn_data = api_data[0]
        metadata = {}
        
        # Extract abstract
        if "abstract" in ssrn_data:
            metadata["abstractNote"] = ssrn_data["abstract"]
        
        # Extract keywords/tags
        if "keywords" in ssrn_data:
            metadata["tags"] = ssrn_data["keywords"]
        
        # Extract publication date
        if "paperDate" in ssrn_data:
            metadata["date"] = pd.to_datetime(ssrn_data["paperDate"], errors="coerce")
            if pd.notna(metadata["date"]):
                metadata["date"] = metadata["date"].strftime("%Y-%m-%d")
        
        # Extract publication title
        if "publicationDetails" in ssrn_data and ssrn_data["publicationDetails"]:
            journal_info = ssrn_data["publicationDetails"][0] if isinstance(ssrn_data["publicationDetails"], list) else {}
            if journal_info and "journalName" in journal_info:
                metadata["publicationTitle"] = journal_info["journalName"]
        
        # Extract title (if not already present)
        if "title" in ssrn_data:
            metadata["title"] = ssrn_data["title"]
        
        # Extract authors
        if "authors" in ssrn_data and ssrn_data["authors"]:
            creators = []
            for author in ssrn_data["authors"]:
                if not isinstance(author, dict):
                    continue
                
                first_name = author.get("firstName", "")
                last_name = author.get("lastName", "")
                if first_name or last_name:
                    creators.append({
                        "firstName": first_name,
                        "lastName": last_name,
                        "creatorType": "author"
                    })
            
            if creators:
                metadata["creators"] = creators
        
        # Set DOI using SSRN paper ID
        if "id" in ssrn_data:
            metadata["doi"] = f"10.2139/ssrn.{ssrn_data['id']}"
        
        # Set item type
        metadata["itemType"] = "journalArticle"
        
        return metadata
