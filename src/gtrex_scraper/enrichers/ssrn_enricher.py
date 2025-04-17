"""
ssrn_enricher.py

Enriches metadata using SSRN API data, fetched from the SSRN API.
This enricher is particularly useful for academic papers hosted on SSRN.
"""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import pandas as pd
from curl_cffi import requests as curl_requests

from ..utils.utils import has_value, is_empty_or_nan
from .base_enricher import BaseEnricher


class SsrnEnricher(BaseEnricher):
    """
    Enriches metadata for SSRN papers by extracting information
    from the SSRN API.
    """
    
    def __init__(self):
        """
        Initialize the SSRN enricher.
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
    
    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Enrich metadata using SSRN data.
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        try:
            # Extract the SSRN paper ID from the URL
            paper_id = self._extract_paper_id(metadata)
            if not paper_id:
                return None
                
            # Fetch data from SSRN API
            ssrn_data = await self._fetch_ssrn_data(paper_id)
            if not ssrn_data:
                return None
                
            # Transform SSRN data to standard format
            ssrn_metadata = self._transform_ssrn_to_metadata(ssrn_data)
            
            # Track statistics - compare with original metadata directly
            self._update_stats(metadata, ssrn_metadata)
            
            # Return just the SSRN metadata without internal merging
            # Let the EnrichmentPipeline handle priority-based merging
            return ssrn_metadata
        except Exception as e:
            print(f"Error enriching metadata with SSRN: {e}")
            return None
    
    def _extract_paper_id(self, metadata: Dict[str, Any]) -> Optional[str]:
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
    
    async def _fetch_ssrn_data(self, paper_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch data from SSRN API for the given paper ID.
        
        Args:
            paper_id: The SSRN paper ID to fetch data for
            
        Returns:
            Optional[Dict[str, Any]]: The SSRN data or None
        """
        url = f"https://api.ssrn.com/papers/v1/papers/{paper_id}"
        
        # Use ThreadPoolExecutor for synchronous curl request
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = await asyncio.get_event_loop().run_in_executor(
                executor, 
                lambda: self._make_curl_request(url)
            )
        
        if response and response.status_code == 200:
            try:
                return response.json()
            except Exception as e:
                print(f"Error parsing SSRN response: {e}")
                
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
    
    def _transform_ssrn_to_metadata(self, ssrn_data: Dict[str, Any]) -> Dict[str, Any]:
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
    
    def _merge_metadata(self, base_metadata: Dict[str, Any], new_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.
        
        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from SSRN
            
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
