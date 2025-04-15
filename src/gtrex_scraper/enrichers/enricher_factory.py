"""
enricher_factory.py

Creates and manages enricher instances for different metadata enrichment sources.
This allows dynamic loading of enrichers based on metadata characteristics.
"""

from typing import List, Dict, Any, Optional

from .base_enricher import BaseEnricher

# Import all standard enrichers
try:
    from .crossref_enricher import CrossRefEnricher
    from .openalex_enricher import OpenAlexEnricher
    from .jstor_enricher import JstorEnricher
    from .ssrn_enricher import SsrnEnricher
except ImportError as e:
    # Handle the case where some enrichers aren't available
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
        Each enricher is registered only if its import was successful.
        """
        # Register JSTOR enricher
        if 'JstorEnricher' in globals():
            self.register_enricher(JstorEnricher())
            
        # Register SSRN enricher
        if 'SsrnEnricher' in globals():
            self.register_enricher(SsrnEnricher())

        # Register CrossRef enricher
        if 'CrossRefEnricher' in globals():
            self.register_enricher(CrossRefEnricher())
            
        # Register OpenAlex enricher
        if 'OpenAlexEnricher' in globals():
            self.register_enricher(OpenAlexEnricher())
            
        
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
