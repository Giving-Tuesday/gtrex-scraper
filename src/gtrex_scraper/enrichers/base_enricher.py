"""
base_enricher.py

Defines an abstract base class for all enricher implementations.
An enricher is responsible for enriching metadata with additional
information from external sources (e.g., Crossref, OpenAlex, etc.).
"""

from abc import ABC, abstractmethod
import asyncio
from typing import Any, Dict, Optional

import httpx

from gtrex_scraper.utils.utils import is_empty_or_nan


class BaseEnricher(ABC):
    def __init__(self):
        """Initialize common enricher properties."""
        self.enrichment_stats = {
            'total_enriched': 0,
            'fields_enriched': {}
        }
        self.HEADERS = {
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }


    def _merge_metadata(self, base_metadata: Dict[str, Any], new_metadata: Dict[str, Any], 
                        preferred_fields: Dict[str, bool] = None) -> Dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.
        
        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from the enricher
            preferred_fields: Dictionary of fields to prefer from this enricher
            
        Returns:
            Dict[str, Any]: The merged metadata dictionary
        """
        merged = dict(base_metadata)  # Make a copy
        
        # Process each field in the new metadata
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue
                
            # Add the new value if:
            # 1. The field doesn't exist in the base metadata
            # 2. The base metadata field is empty
            # 3. This field is in the preferred_fields list
            if (key not in merged or 
                is_empty_or_nan(merged[key]) or 
                (preferred_fields and preferred_fields.get(key, False))):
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
    
    
    async def _fetch_data(self, url, params=None, max_retries=5, base_delay=1):
        """Generic method to fetch data with retry logic"""
        retries = 0
        async with httpx.AsyncClient(follow_redirects=True) as client:
            while retries <= max_retries:
                try:
                    response = await client.get(url, params=params, headers=self.HEADERS)
                    if response.status_code == 429:
                        retry_after = int(response.headers.get("Retry-After", retries + 1))
                        delay = max(base_delay * (2**retries), retry_after)
                        await asyncio.sleep(delay)
                        retries += 1
                        continue
                    
                    if response.status_code == 200:
                        return response.json()
                    
                    return None
                except Exception as e:
                    delay = base_delay * (2**retries)
                    await asyncio.sleep(delay)
                    retries += 1
            
            return None

    @abstractmethod
    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        For example, a DOI-based enricher might check if the metadata
        contains a DOI field.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        pass

    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Template method for enrichment with standardized error handling.
        
        This method implements the common workflow for all enrichers:
        1. Extract identifiers from metadata
        2. Fetch data from external source
        3. Transform data to standard format
        4. Update statistics
        
        Subclasses should implement the abstract methods:
        - _extract_identifiers
        - _fetch_source_data
        - _transform_to_metadata
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        try:
            # Get identifiers needed for enrichment
            identifiers = self._extract_identifiers(metadata)
            if not identifiers:
                return None
                
            # Fetch data from external source
            source_data = await self._fetch_source_data(identifiers)
            if not source_data:
                return None
                
            # Transform source data to standard format
            transformed_data = self._transform_to_metadata(source_data)
            
            # Update statistics
            self._update_stats(metadata, transformed_data)
            
            return transformed_data
        except Exception as e:
            print(f"Error enriching metadata with {self.__class__.__name__}: {e}")
            return None

    @abstractmethod
    def _extract_identifiers(self, metadata: Dict[str, Any]) -> Any:
        """
        Extract identifiers needed for enrichment from metadata.
        
        Args:
            metadata: The metadata to extract identifiers from
            
        Returns:
            Any: The extracted identifiers (could be a string, list, dict, etc.)
        """
        pass

    @abstractmethod
    async def _fetch_source_data(self, identifiers: Any) -> Any:
        """
        Fetch data from the external source using identifiers.
        
        Args:
            identifiers: The identifiers to use for fetching data
            
        Returns:
            Any: The fetched data
        """
        pass

    @abstractmethod
    def _transform_to_metadata(self, source_data: Any) -> Dict[str, Any]:
        """
        Transform source data to standard metadata format.
        
        Args:
            source_data: The data from the external source
            
        Returns:
            Dict[str, Any]: The transformed metadata
        """
        pass
