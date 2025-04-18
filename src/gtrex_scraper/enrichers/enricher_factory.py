"""
enricher_factory.py

Creates and manages enricher instances for different metadata enrichment sources.
This allows dynamic loading of enrichers based on metadata characteristics.
"""

from typing import Any, Dict, List

from .base_enricher import BaseEnricher

try:
    from .crossref_enricher import CrossrefEnricher
    from .jstor_enricher import JSTOREnricher
    from .openalex_enricher import OpenAlexEnricher
    from .ssrn_enricher import SSRNEnricher
except ImportError as e:
    import logging
    logging.warning(f"Could not import one or more enrichers: {e}")

class EnricherFactory:
    def __init__(self):
        """
        Initialize the enricher factory with an empty list of enrichers.
        Then register all standard enrichers.
        """
        self.enrichers: List[BaseEnricher] = []
        
        # Auto-register known enrichers on initialization
        self._register_known_enrichers()

    def _register_known_enrichers(self):
        """
        Register the standard enrichers that are always available.
        """
        # Register JSTOR and SSRN first (highest priority among enrichers)
        self.register_enricher(JSTOREnricher())
        self.register_enricher(SSRNEnricher())
        
        # Register other enrichers
        self.register_enricher(OpenAlexEnricher())
        self.register_enricher(CrossrefEnricher())  # Lowest priority        

        
    def register_enricher(self, enricher: BaseEnricher) -> None:
        """
        Register a new enricher to be used by the factory.
        
        Args:
            enricher: An instance of a class implementing BaseEnricher
        """
        self.enrichers.append(enricher)
        
    def get_all_enrichers(self) -> List[BaseEnricher]:
        """
        Get all registered enrichers.
        
        Returns:
            List[BaseEnricher]: List of all registered enrichers
        """
        return self.enrichers
        
    def create_enrichers(self, metadata: Dict[str, Any]) -> List[BaseEnricher]:
        """
        Create a list of appropriate enrichers for the given metadata.
        
        Args:
            metadata: The metadata to be enriched
            
        Returns:
            List[BaseEnricher]: List of enrichers that can handle this metadata
        """
        return [
            enricher for enricher in self.enrichers 
            if enricher.can_enrich(metadata)
        ]
