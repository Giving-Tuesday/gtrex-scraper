"""
EnrichmentPipeline

Manages a sequence of enrichers that add or update metadata fields
by querying external APIs or services (e.g., CrossRef, OpenAlex, SSRN, JSTOR).
"""

import asyncio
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

    async def process(self, metadata):
        """
        Process metadata with each enricher in sequence. Whenever an enricher
        can improve or add data, the returned data is merged with current metadata.

        Args:
            metadata (dict): The metadata dictionary so far.

        Returns:
            dict: A dictionary containing the enriched metadata.
        """
        for enricher in self.enrichers:
            if enricher.can_enrich(metadata):
                new_data = await enricher.enrich(metadata)
                if new_data:
                    metadata = self.merge_metadata(metadata, new_data)

        return metadata

    def merge_metadata(self, base_metadata, new_metadata):
        """
        Merge new metadata fields into the base metadata. By default, we only
        overwrite a field if the existing value is None or empty.

        Args:
            base_metadata (dict): The existing metadata dictionary.
            new_metadata (dict): New metadata from the current enricher.

        Returns:
            dict: The merged metadata dictionary.
        """
        merged = dict(base_metadata)
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue
                
            if key not in merged or is_empty_or_nan(merged[key]):
                merged[key] = value
        return merged

