"""
ssrn_enricher.py

Enriches metadata using SSRN API data, fetched from the SSRN API.
This enricher is particularly useful for academic papers hosted on SSRN.
"""

import re
from typing import Any, Dict, Optional

import pandas as pd

from ..base_enricher import BaseEnricher


class SSRNEnricher(BaseEnricher):
    """
    Enriches metadata for SSRN papers by extracting information
    from the SSRN API.
    """

    def __init__(self):
        """
        Initialize the SSRN enricher.
        """
        super().__init__()
        self.base_url = "https://api.ssrn.com/papers/v1/papers/"
        
    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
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
        if metadata and "link" in metadata and isinstance(metadata["link"], str):
            return "papers.ssrn.com" in metadata["link"]
            
        return False
    
    def _extract_identifiers(self, metadata: Dict[str, Any]) -> Optional[str]:
        """
        Extract the SSRN paper ID from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            Optional[str]: The SSRN paper ID or None
        """
        # Try to get it from the link
        link = metadata.get("link") or metadata.get("url")
        if not link or not isinstance(link, str):
            return None
            
        # Extract SSRN paper ID using regex
        match = re.search(r"abstract[_]?id=(\d+)", link)
        if match:
            return match.group(1)
            
        return None
    
    async def _fetch_source_data(self, paper_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch data from SSRN API for the given paper ID.
        
        Args:
            paper_id: The SSRN paper ID to fetch data for
            
        Returns:
            Optional[Dict[str, Any]]: The SSRN data or None
        """
        url = f"{self.base_url}{paper_id}"
        return await self._fetch_data(url)
    
    def _transform_to_metadata(self, ssrn_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform SSRN data to standard metadata format.
        
        Args:
            ssrn_data: The SSRN data
            
        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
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
