"""
MetadataService

Core facade that coordinates fetching, extracting, and enriching metadata.
Provides a simple interface for users to request metadata extraction
without needing direct knowledge of how fetchers, extractors, or enrichers work.
"""

import asyncio
from typing import Any

from gtrex_scraper.models import FetcherResponse


class MetadataService:
    def __init__(self, fetcher_factory, extraction_pipeline, enrichment_pipeline, max_concurrent_fetchers=20):
        """
        Initialize the MetadataService with the factories and pipelines needed
        for processing.

        Args:
            fetcher_factory: An instance of FetcherFactory that can create fetchers.
            extraction_pipeline: A pipeline for extraction.
            enrichment_pipeline: A pipeline for enrichment.
            max_concurrent_fetchers: Maximum number of concurrent fetchers (default: 20)
        """
        self.fetcher_factory = fetcher_factory
        self.extraction_pipeline = extraction_pipeline
        self.enrichment_pipeline = enrichment_pipeline
        self.fetcher_semaphore = asyncio.Semaphore(max_concurrent_fetchers)

    async def process_batch(self, article_infos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Process a of articles in three phases:
        1. Fetch all content
        2. Extract metadata from all content
        3. Enrich all metadata

        Args:
            article_infos: List of article info dictionaries
                e.g., [{'url': '...', 'domain': '...', 'id': '...'}, ...]

        Returns:
            List of enriched metadata dictionaries
        """
        # Phase 1: Fetch all content in parallel
        fetcher_responses = await self._fetch_all(article_infos)
        
        # Phase 2: Extract metadata using extraction pipeline
        extractor_responses = await self.extraction_pipeline.process_batch(fetcher_responses)
        
        # Phase 3: Enrich metadata using enrichment pipeline
        enricher_responses = await self.enrichment_pipeline.process_batch(extractor_responses)

        # Return just the metadata (without priorities)
        return [response.metadata for response in enricher_responses]

    async def _fetch_all(self, article_infos: list[dict[str, Any]]) -> list[FetcherResponse]:
        """
        Fetch content for all articles in parallel.
        
        Args:
            article_infos: List of article info dictionaries
            
        Returns:
            List of FetcherResponse objects
        """
        fetch_tasks = []
        
        for article_info in article_infos:
            fetcher = self.fetcher_factory.create_fetcher(article_info)
            task = asyncio.create_task(self._fetch_one(fetcher, article_info))
            fetch_tasks.append(task)
        
        results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
        
        # Filter out any errors and return valid FetcherResponse objects
        fetcher_responses = []
        for result in results:
            if not isinstance(result, Exception):
                fetcher_responses.append(result)
                
        return fetcher_responses
    
    async def _fetch_one(self, fetcher, article_info: dict[str, Any]) -> FetcherResponse:
        """
        Helper method to fetch one article.
        
        Args:
            fetcher: The fetcher to use
            article_info: Article info dictionary
            
        Returns:
            FetcherResponse: Standardized response from the fetcher
        """
        async with self.fetcher_semaphore: 
            try:
                return await fetcher.fetch(article_info)
            except Exception as e:
                print(f"Error fetching {article_info.get('url', 'unknown URL')}: {e}")
                raise
