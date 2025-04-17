"""
ExtractionPipeline

Manages a sequence of extractors to process fetched content
and produce metadata. Each extractor tries to add or refine metadata.
"""

import asyncio
import inspect
from typing import Dict, Any, List

from bs4 import BeautifulSoup

from gtrex_scraper.utils.utils import is_empty_or_nan
from gtrex_scraper.extractors.base_extractor import BaseExtractor
from gtrex_scraper.extractors.zotero_extractor import ZoteroExtractor
from gtrex_scraper.extractors.metatag_extractor import MetatagExtractor
from gtrex_scraper.extractors.jsonld_extractor import JsonLdExtractor
from gtrex_scraper.extractors.adobe_digital_data_extractor import AdobeDigitalDataExtractor
from gtrex_scraper.core.priorities import *

class ExtractionPipeline:
    def __init__(self, extractors):
        """
        Initialize the pipeline with a list of extractors. Each extractor
        should comply with a common interface: 'can_extract(content, metadata)' and
        'extract(content, metadata)'.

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
            tuple: (metadata, source_priorities) where metadata is a dictionary containing all
                combined metadata from the extractors, and source_priorities is a dictionary
                tracking which source provided each field.
        """
        # Initialize metadata with article_info
        metadata = dict(article_info)  # Start with all article_info fields
        
        # Initialize source priorities tracking
        source_priorities = {}
        # Pre-populate source priorities for article_info fields
        for key in article_info:
            source_priorities[key] = PRIORITY_OTHER_EXTRACTORS  # Give them a default priority
        
        if isinstance(content, str):
            soup = BeautifulSoup(content, 'lxml')
        else:
            soup = content

        for extractor in self.extractors:
            if extractor.can_extract(soup, article_info):
                # Determine priority based on extractor type
                priority = self._get_extractor_priority(extractor)
                
                # Call the extract method
                result = extractor.extract(soup, article_info)
                
                # Check if result is a coroutine (from async method) and await it if necessary
                if inspect.iscoroutine(result):
                    new_data = await result
                else:
                    new_data = result
                    
                if new_data:
                    metadata, source_priorities = self.merge_metadata(
                        metadata, new_data, priority, source_priorities
                    )

        # Return both metadata and source priorities
        return metadata, source_priorities


    def merge_metadata(self, base_metadata, new_metadata, source_priority, source_priorities):
        """
        Merge new metadata fields into the base metadata, considering source priority.
        
        Args:
            base_metadata (dict): The existing metadata dictionary.
            new_metadata (dict): New metadata from the current extractor.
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
            # Overwrite if new source has higher priority (lower number)
            elif key in updated_priorities and source_priority < updated_priorities[key]:
                merged[key] = value
                updated_priorities[key] = source_priority
        
        return merged, updated_priorities
    
    def _get_extractor_priority(self, extractor):
        """
        Determine the priority level of an extractor based on its type.
        
        Args:
            extractor (BaseExtractor): The extractor instance
            
        Returns:
            int: Priority level (lower number = higher priority)
        """
        # Check if it's a domain-specific extractor
        if extractor.__class__.__module__.startswith('gtrex_scraper.extractors.domain_specific'):
            return PRIORITY_DOMAIN_SPECIFIC
        
        # Check specific extractor types
        if isinstance(extractor, ZoteroExtractor):
            return PRIORITY_ZOTERO
        elif isinstance(extractor, MetatagExtractor):
            return PRIORITY_METATAG
        elif isinstance(extractor, JsonLdExtractor):
            return PRIORITY_JSONLD
        elif isinstance(extractor, AdobeDigitalDataExtractor):
            return PRIORITY_ADOBE
        
        # Default for other extractors
        return PRIORITY_OTHER_EXTRACTORS
