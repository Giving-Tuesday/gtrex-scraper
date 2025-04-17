"""
base_enricher.py

Defines an abstract base class for all enricher implementations.
An enricher is responsible for enriching metadata with additional
information from external sources (e.g., CrossRef, OpenAlex, etc.).
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class BaseEnricher(ABC):
    """
    Abstract base class for enrichers. Each enricher must implement:
      1. can_enrich(metadata) -> bool
      2. enrich(metadata) -> dict
    """
    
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

    @abstractmethod
    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Performs the actual metadata enrichment. Returns a dictionary
        containing the enriched metadata or None if enrichment fails.
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        pass
