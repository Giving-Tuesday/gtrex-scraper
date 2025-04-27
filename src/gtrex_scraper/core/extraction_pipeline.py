"""
ExtractionPipeline

Manages a sequence of extractors to process fetched content
and produce metadata. Each extractor tries to add or refine metadata.
"""

import asyncio
from datetime import datetime
from typing import Any

from gtrex_scraper.core.priorities import (
    PRIORITY_DOMAIN_SPECIFIC,
    PRIORITY_ENHANCED_ABSTRACT,
)
from gtrex_scraper.models import (
    ExtractorResponse,
    FetcherResponse,
    MergedMetadataResponse,
    MetadataContribution,
)
from gtrex_scraper.utils import is_empty_or_nan, setup_logger

logger = setup_logger(__name__)

class ExtractionPipeline:

    def __init__(self, extractors):
        """
        Initialize the batch extraction pipeline with a list of extractors.

        Args:
            extractors: A list of extractor instances
        """
        self.extractors = extractors
        
        # Categorize extractors based on their self-declared IO_BOUND status
        self.cpu_bound_extractors = [e for e in extractors if not e.is_io_bound]
        self.io_bound_extractors = [e for e in extractors if e.is_io_bound]
        self.io_semaphore = asyncio.Semaphore(20)
        
    async def process_batch(self, fetcher_responses: list[FetcherResponse]) -> list[MergedMetadataResponse]:
        """
        Process multiple FetcherResponses with extractors in parallel.
        
        Args:
            fetcher_responses: List of FetcherResponse objects
            
        Returns:
            List of ExtractorResponse objects containing merged metadata from all extractors
        """
        # For empty input, return empty output
        if not fetcher_responses:
            return []
        
        # Create tasks for processing each response concurrently
        tasks = [
            self._process_single_response(response) 
            for response in fetcher_responses
        ]
        
        # Process all responses concurrently and return results
        return await asyncio.gather(*tasks)

    async def _process_single_response(self, response: FetcherResponse) -> MergedMetadataResponse:
        """
        Process a single FetcherResponse with all applicable extractors.
        
        Args:
            response: A FetcherResponse object
            
        Returns:
            An ExtractorResponse object containing merged metadata from all extractors
        """
        # Initialize metadata with article_metadata from the FetcherResponse
        base_metadata = dict(response.article_metadata)
        
        # Add any important fetch-specific metadata (like pdf_path)
        if response.fetch_metadata and 'pdf_path' in response.fetch_metadata:
            base_metadata['pdf_path'] = response.fetch_metadata['pdf_path']
                
        # Add content_type to metadata
        base_metadata['content_type'] = response.content_type
        
        # Collect all extractor results
        all_results = []
        
        # Create tasks for all applicable IO-bound extractors
        io_tasks = []
        for extractor in self.io_bound_extractors:
            if extractor.can_extract(response):
                # Create task for extraction
                task = asyncio.create_task(self._run_single_io_extractor(extractor, response))
                io_tasks.append(task)
        
        # Process with CPU-bound extractors (collect results)
        for extractor in self.cpu_bound_extractors:
            if extractor.can_extract(response):
                result = extractor.extract(response)
                if result:
                    all_results.append(result)
        
        # Process all IO-bound tasks concurrently
        if io_tasks:
            # Wait for all IO-bound extractors to complete for this response
            io_results = await asyncio.gather(*io_tasks)
            
            # Filter out None results and ensure they are ExtractorResponse objects
            io_results = [result for result in io_results if result and isinstance(result, ExtractorResponse)]
            
            # Add IO results to all results
            all_results.extend(io_results)
        
        # Merge all results at once
        if all_results:
            # Merge all results and get a combined ExtractorResponse
            return self._merge_extraction_responses(base_metadata, all_results)
        else:
            # No results, just use the base metadata
            # Create an empty MergedMetadataResponse with just the base metadata
            return MergedMetadataResponse(
                metadata=base_metadata,
                contributions=[],
                field_sources={key: "ExtractionPipeline" for key in base_metadata},
                field_priorities={key: 50 for key in base_metadata},
                timestamp=datetime.now()
            )
    async def _run_single_io_extractor(self, extractor, response: FetcherResponse) -> ExtractorResponse | None:
        """
        Run a single IO-bound extractor and return its result.
        """
        try:
            async with self.io_semaphore:
                result = extractor.extract(response)
                if asyncio.iscoroutine(result):
                    result = await result
            return result
        except Exception as e:
            logger.error(f"Error with {extractor.__class__.__name__}: {e}")
            return None
        
    def _merge_extraction_responses(self, base_metadata: dict[str, Any], 
                                responses: list[ExtractorResponse]) -> MergedMetadataResponse:
        """Merge extraction responses and return a combined MergedMetadataResponse."""
        
        merged = dict(base_metadata)  # Make a copy
        field_priorities = {}  # Start with an empty field priorities dictionary
        field_sources = {}  # Track which extractor each field came from
        
        # Initialize field priorities and sources for base metadata fields
        for key in base_metadata:
            field_priorities[key] = 50  # Default priority
            field_sources[key] = "ExtractionPipeline"  # Default source
        
        # Sort by priority (lower is higher priority)
        sorted_responses = sorted(responses, key=lambda x: x.priority)
        
        # Create contributions list for the merged response
        contributions = []
        
        for response in sorted_responses:
            # Add this response to the contributions
            contribution = MetadataContribution(
                source=response.source,
                is_enricher=False,  # This is from an extractor
                metadata=response.metadata,
                priority=response.priority,
                confidence=response.confidence,
                timestamp=response.extraction_time,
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
        return MergedMetadataResponse(
            metadata=merged,
            contributions=contributions,
            field_sources=field_sources,
            field_priorities=field_priorities
        )
