"""
EnrichmentPipeline

Manages a sequence of enrichers that add or update metadata fields
by querying external APIs or services (e.g., CrossRef, OpenAlex, SSRN, JSTOR).
"""
from ..core.priorities import *
from ..enrichers.crossref_enricher import CrossRefEnricher
from ..enrichers.jstor_enricher import JstorEnricher
from ..enrichers.openalex_enricher import OpenAlexEnricher
from ..enrichers.ssrn_enricher import SsrnEnricher
from ..utils.utils import is_empty_or_nan


class EnrichmentPipeline:
    def __init__(self, enrichers):
        """
        Initialize the pipeline with a list of enrichers. Each enricher
        should comply with a common interface: 'can_enrich(metadata)' and
        'enrich(metadata)'.

        Args:
            enrichers (list): A list of enricher instances, ordered by priority.
        """
        self.enrichers = enrichers

    async def process(self, metadata, source_priorities=None):
        """
        Process metadata with each enricher in sequence. Whenever an enricher
        can improve or add data, the returned data is merged with current metadata.

        Args:
            metadata (dict): The metadata dictionary so far.
            source_priorities (dict, optional): Dictionary tracking the priority source for each field.
                                               If None, will initialize with default priorities.

        Returns:
            dict: A dictionary containing the enriched metadata.
        """
        # Initialize source priorities tracking if not provided
        if source_priorities is None:
            source_priorities = {}
            
            # Pre-populate source priorities from existing metadata
            # This ensures enrichers respect the priorities of extractors
            for key in metadata:
                # Assume data from extractors has at least PRIORITY_OTHER_EXTRACTORS
                source_priorities[key] = PRIORITY_OTHER_EXTRACTORS
        
        for enricher in self.enrichers:
            if enricher.can_enrich(metadata):
                # Determine priority based on enricher type
                priority = self._get_enricher_priority(enricher)
                
                new_data = await enricher.enrich(metadata)
                if new_data:
                    metadata, source_priorities = self.merge_metadata(
                        metadata, new_data, priority, source_priorities
                    )

        return metadata, source_priorities

    def merge_metadata(self, base_metadata, new_metadata, source_priority, source_priorities):
        """
        Merge new metadata fields into the base metadata, considering source priority.
        
        Args:
            base_metadata (dict): The existing metadata dictionary.
            new_metadata (dict): New metadata from the current enricher.
            source_priority (int): Priority level of the source (lower number = higher priority)
            source_priorities (dict): Dictionary tracking the priority source for each field
            
        Returns:
            tuple: (merged_metadata, updated_source_priorities)
        """
        
        merged = dict(base_metadata)  # Make a copy
        updated_priorities = dict(source_priorities)  # Make a copy
        
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue
                
            # Always overwrite if current value is empty/null
            if key not in merged or is_empty_or_nan(merged[key]):
                merged[key] = value
                updated_priorities[key] = source_priority
            elif key in updated_priorities and source_priority < updated_priorities[key]:
                merged[key] = value
                updated_priorities[key] = source_priority
        return merged, updated_priorities
    
    def _get_enricher_priority(self, enricher):
        """
        Determine the priority level of an enricher based on its type.
        
        Args:
            enricher: The enricher instance
            
        Returns:
            int: Priority level (lower number = higher priority)
        """
        # Special case for JSTOR and SSRN enrichers (treated as domain-specific)
        if isinstance(enricher, JstorEnricher) or isinstance(enricher, SsrnEnricher):
            return PRIORITY_JSTOR_SSRN
        
        # Check specific enricher types
        if isinstance(enricher, OpenAlexEnricher):
            return PRIORITY_OPENALEX
        elif isinstance(enricher, CrossRefEnricher):
            return PRIORITY_CROSSREF
        
        # Default for other enrichers
        return PRIORITY_OTHER_EXTRACTORS  # Same as general extractors
