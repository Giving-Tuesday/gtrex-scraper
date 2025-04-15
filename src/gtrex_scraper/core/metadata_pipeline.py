"""
MetadataPipeline

Manages a sequence of extractors to process fetched content
and produce metadata. Each extractor tries to add or refine metadata.
"""

import asyncio
import inspect

from gtrex_scraper.utils.utils import is_empty_or_nan

class MetadataPipeline:
    def __init__(self, extractors):
        """
        Initialize the pipeline with a list of extractors. Each extractor
        should comply with a common interface: 'can_extract(url, content)' and
        'extract(url, content)'.

        Args:
            extractors (list): A list of extractor instances, ordered by priority.
        """
        self.extractors = extractors

    async def process(self, content, article_info):
        """
        Process fetched content with each extractor in sequence.
        Whenever an extractor can extract, it merges new data with the current metadata.

        Args:
            content (str or dict): The fetched content to analyze. Could be HTML or PDF data.
            article_info (dict): Additional info (e.g. domain, url, id) that extractors may need.

        Returns:
            dict: A dictionary containing all combined metadata from the extractors.
        """
        # We'll keep the metadata in a simple dictionary
        # Each extractor is responsible for returning partial or complete metadata
        metadata = {}

        for extractor in self.extractors:
            if extractor.can_extract(article_info.get("url"), content):
                # Call the extract method
                result = extractor.extract(article_info.get("url"), content)
                
                # Check if result is a coroutine (from async method) and await it if necessary
                if inspect.iscoroutine(result):
                    new_data = await result
                else:
                    new_data = result
                    
                if new_data:
                    metadata = self.merge_metadata(metadata, new_data)

        return metadata

    def merge_metadata(self, base_metadata, new_metadata):
        """
        Merge new metadata fields into the base metadata.
        By default, we overwrite only if a field doesn't exist or is empty in 'base_metadata'.

        Args:
            base_metadata (dict): The existing metadata dictionary.
            new_metadata (dict): New metadata from the current extractor.

        Returns:
            dict: The merged metadata dictionary.
        """
        merged = dict(base_metadata)  # Make a copy
        for key, value in new_metadata.items():
            if key not in merged or is_empty_or_nan(merged[key]):
                merged[key] = value
        return merged
