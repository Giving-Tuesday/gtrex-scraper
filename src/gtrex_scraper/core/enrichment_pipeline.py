"""
EnrichmentPipeline

Manages a sequence of enrichers that add or update metadata fields
by querying external APIs or services (e.g., Crossref, OpenAlex, SSRN, JSTOR).
"""

import asyncio
from datetime import datetime
from typing import Any

from gtrex_scraper.core.priorities import (
    PRIORITY_DOMAIN_SPECIFIC,
    PRIORITY_ENHANCED_ABSTRACT,
)
from gtrex_scraper.enrichers.enricher_factory import EnricherFactory
from gtrex_scraper.models import (
    EnricherResponse,
    MergedMetadataResponse,
    MetadataContribution,
)
from gtrex_scraper.utils import is_empty_or_nan, setup_logger, validate_doi_field

logger = setup_logger(__name__)

class EnrichmentPipeline:
    ENRICHER_IDENTIFIER_MAP = {
        'OpenAlexEnricher': ['doi'],
        'CrossrefEnricher': ['doi'],
        'SSRNEnricher': ['ssrn_id'],
        'JSTOREnricher': ['jstor_id']
    }
    
    def __init__(self):
        """
        Initialize the EnrichmentPipeline using the EnricherFactory.
        """
        self.enricher_factory = EnricherFactory()
        self.enrichers = self.enricher_factory.enrichers
        
        self.batch_enrichers = [e for e in self.enrichers if getattr(e, 'MAX_BATCH_SIZE', 1) > 1]
        self.single_id_enrichers = [e for e in self.enrichers if getattr(e, 'MAX_BATCH_SIZE', 1) <= 1]
    
    async def run(self, extraction_responses: list[MergedMetadataResponse]) -> list[MergedMetadataResponse]:
        """
        Run the enrichment pipeline on a list of MergedMetadataResponse objects.
        
        Args:
            extraction_responses: List of MergedMetadataResponse objects
            
        Returns:
            List of MergedMetadataResponse objects containing enriched metadata
        """
        # For empty input, return empty output
        if not extraction_responses:
            return []
        
        # Step 1: Collect identifiers for batch-capable enrichers
        identifier_map = self._collect_identifiers(extraction_responses)
        
        # Step 2: Prefetch data for batch-capable enrichers concurrently
        prefetch_tasks = []
        for enricher in self.batch_enrichers:
            enricher_name = enricher.__class__.__name__
            supported_types = self.ENRICHER_IDENTIFIER_MAP.get(enricher_name, [])
            
            for id_type in supported_types:
                if id_type in identifier_map and identifier_map[id_type]:
                    # Prefetch all identifiers of this type
                    task = asyncio.create_task(
                        enricher.fetch_data(list(identifier_map[id_type]), use_cache=True)
                    )
                    prefetch_tasks.append(task)
            
        # Wait for all prefetch tasks to complete
        if prefetch_tasks:
            await asyncio.gather(*prefetch_tasks)
        
        # Step 3: Process all extraction responses concurrently
        tasks = [
            self._process_single_response(response)
            for response in extraction_responses
        ]
        
        # Process all responses concurrently and return results
        return await asyncio.gather(*tasks)
    
    async def _process_single_response(self, extraction_response: MergedMetadataResponse) -> MergedMetadataResponse:
        """
        Process a single MergedMetadataResponse with all applicable enrichers.
        
        Args:
            extraction_response: A MergedMetadataResponse object
            
        Returns:
            A MergedMetadataResponse object containing enriched metadata
        """
        # Start with the metadata from the extraction response
        base_metadata = dict(extraction_response.metadata)
        
        # Collect all enricher results
        all_results = []
        
        # Create tasks for all applicable enrichers
        batch_tasks = []
        batch_enrichers = []
        
        # First add batch enrichers (they have prefetched data)
        for enricher in self.batch_enrichers:
            if enricher.can_enrich(base_metadata):
                batch_tasks.append(enricher.enrich(base_metadata))
                batch_enrichers.append(enricher)
        
        # Process batch enrichers
        if batch_tasks:
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
            for i, result in enumerate(batch_results):
                if not isinstance(result, Exception) and result and result.metadata:
                    all_results.append(result)
                elif isinstance(result, Exception):
                    logger.error(f"Error processing metadata with {batch_enrichers[i].__class__.__name__}: {result}")
        
        # Process single-id enrichers
        single_tasks = []
        single_enrichers = []
        
        for enricher in self.single_id_enrichers:
            if enricher.can_enrich(base_metadata):
                single_tasks.append(enricher.enrich(base_metadata))
                single_enrichers.append(enricher)
        
        if single_tasks:
            single_results = await asyncio.gather(*single_tasks, return_exceptions=True)
            for i, result in enumerate(single_results):
                if not isinstance(result, Exception) and result and result.metadata:
                    all_results.append(result)
                elif isinstance(result, Exception):
                    logger.error(f"Error processing metadata with {single_enrichers[i].__class__.__name__}: {result}")
        
        # Merge all results at once
        if all_results:
            # Merge all results and get a combined MergedMetadataResponse
            return self._merge_enrichment_responses(base_metadata, all_results, extraction_response)
        else:
            # No results, just use the base metadata
            # Create a MergedMetadataResponse that preserves the original extraction contributions
            return MergedMetadataResponse(
                metadata=validate_doi_field(base_metadata),
                contributions=extraction_response.contributions,  # Keep original extractor contributions
                field_sources=extraction_response.field_sources,  # Keep original field sources
                field_priorities=extraction_response.field_priorities,  # Keep original field priorities
                timestamp=datetime.now()
            )
        
    def _collect_identifiers(self, extraction_responses: list[MergedMetadataResponse]) -> dict[str, set[str]]:
        """
        Collect all identifiers from extraction responses for batch processing.
        """
        # Initialize with all types from the map
        all_id_types = set()
        for types in self.ENRICHER_IDENTIFIER_MAP.values():
            all_id_types.update(types)
        
        identifier_map = {id_type: set() for id_type in all_id_types}
        
        # Find one enricher for each identifier type
        id_type_to_enricher = {}
        for enricher in self.enrichers:
            enricher_name = enricher.__class__.__name__
            supported_types = self.ENRICHER_IDENTIFIER_MAP.get(enricher_name, [])
            for id_type in supported_types:
                # Just need one enricher per identifier type
                if id_type not in id_type_to_enricher:
                    id_type_to_enricher[id_type] = enricher
        
        # Process each extraction response
        for response in extraction_responses:
            metadata = response.metadata
            # For each identifier type
            for id_type, enricher in id_type_to_enricher.items():
                # Only try to extract if the enricher can enrich this metadata
                if enricher.can_enrich(metadata):
                    # Use the enricher's own extraction method
                    ids = enricher._extract_identifiers(metadata)
                    # Add the extracted IDs to our collection (convert list to set)
                    identifier_map[id_type].update(ids)
        
        return identifier_map

    
    def _merge_enrichment_responses(self, base_metadata: dict[str, Any], 
                                responses: list[EnricherResponse], 
                                original_response: MergedMetadataResponse = None) -> MergedMetadataResponse:
        """Merge enrichment responses and return a combined MergedMetadataResponse."""
        
        merged = dict(base_metadata)  # Make a copy
        
        # Start with field priorities and sources from original response if available
        field_priorities = {}
        field_sources = {}
        
        # Initialize contributions list
        contributions = []
        
        # If we have an original response, use its field priorities, sources, and contributions
        if original_response:
            field_priorities = dict(original_response.field_priorities)
            field_sources = dict(original_response.field_sources)
            contributions = list(original_response.contributions)
        else:
            # Initialize field priorities for base metadata fields
            for key in base_metadata:
                field_priorities[key] = 50  # Default priority
                field_sources[key] = "EnrichmentPipeline"  # Default source
        
        # Sort by priority (lower is higher priority)
        sorted_responses = sorted(responses, key=lambda x: x.priority)
        
        for response in sorted_responses:
            # Add this response to the contributions
            contribution = MetadataContribution(
                source=response.source,
                is_enricher=True,  # This is from an enricher
                metadata=response.metadata,
                priority=response.priority,
                confidence=response.confidence,
                timestamp=response.enrichment_time,
                errors=response.errors  # Add this line
            )
            contributions.append(contribution)
            for key, value in response.metadata.items():
                if is_empty_or_nan(value):
                    continue
                    
                # Special case for abstractNote
                if key == 'abstractNote':
                    # If value is a list, find the longest abstract
                    if isinstance(value, list):
                        value = max((str(abstract) for abstract in value if abstract), key=len, default="")
                    
                    # Determine whether to use the new abstract
                    use_new_abstract = (
                        (response.priority != PRIORITY_ENHANCED_ABSTRACT or is_empty_or_nan(merged.get(key)))
                        and (
                            response.priority == PRIORITY_DOMAIN_SPECIFIC
                            or is_empty_or_nan(merged.get(key))
                            or (
                                len(str(value)) > len(str(merged.get(key)))
                                and field_priorities.get(key) != PRIORITY_DOMAIN_SPECIFIC
                            )
                        )
                    )
                    
                    if use_new_abstract:
                        merged[key] = value
                        field_priorities[key] = response.field_priorities.get(key, response.priority)
                        field_sources[key] = response.source  # Track source
                # For all other fields
                else:
                    # Standard priority-based merging
                    if (key not in merged or 
                        is_empty_or_nan(merged[key]) or 
                        (key in field_priorities and response.field_priorities.get(key, response.priority) < field_priorities[key])):
                        merged[key] = value
                        field_priorities[key] = response.field_priorities.get(key, response.priority)
                        field_sources[key] = response.source  # Track source

        # Create and return a MergedMetadataResponse
        merged = validate_doi_field(merged)
        return MergedMetadataResponse(
            metadata=merged,
            contributions=contributions,
            field_sources=field_sources,
            field_priorities=field_priorities,
            timestamp=datetime.now()
        )
