"""
MetadataService

The core facade that coordinates fetching, extracting, and enriching metadata.
This service provides a simple interface for users to request metadata extraction
without needing direct knowledge of how fetchers, extractors, or enrichers work.
"""

import asyncio

class MetadataService:
    def __init__(self, fetcher_factory, extraction_pipeline, enrichment_pipeline):
        """
        Initialize the MetadataService with the factories and pipelines needed
        to perform the entire metadata extraction and enrichment workflow.

        Args:
            fetcher_factory: An instance of FetcherFactory that can create fetchers.
            extraction_pipeline: A pipeline (or manager) of extractors.
            enrichment_pipeline: A pipeline (or manager) of enrichers.
        """
        self.fetcher_factory = fetcher_factory
        self.extraction_pipeline = extraction_pipeline
        self.enrichment_pipeline = enrichment_pipeline

    async def extract_metadata(self, article_info):
        """
        Primary method to manage the workflow of fetching content, extracting metadata,
        and enriching the results.

        Args:
            article_info (dict): Information about the article or URL to process.
                e.g., {
                    'url': 'https://sciencedirect.com/article/...',
                    'domain': 'sciencedirect.com',
                    'id': '12345'
                    ...
                }

        Returns:
            dict: Enriched metadata dictionary with fields like 'title', 'authors',
                  'abstract', etc.
        """
        # 1. Determine the best fetcher for this URL
        fetcher = self.fetcher_factory.create_fetcher(article_info)

        # 2. Fetch the content
        content = await fetcher.fetch(article_info["url"])

        # 3. Extract metadata using the pipeline
        metadata, source_priorities = await self.extraction_pipeline.process(content, article_info)

        # Preserve key article info in metadata for enrichers
        enriched_metadata, updated_priorities = await self.enrichment_pipeline.process(metadata, source_priorities)

        return enriched_metadata
