"""
MetadataService

Core facade that coordinates fetching, extracting, and enriching metadata.
Provides a simple interface for users to request metadata extraction
without needing direct knowledge of how fetchers, extractors, or enrichers work.
"""

import time
from typing import Any

import pandas as pd

from gtrex_scraper.core import EnrichmentPipeline, ExtractionPipeline, FetcherPipeline
from gtrex_scraper.utils import DOCUMENTS_DIR


class MetadataService:
    def __init__(self, query: str, max_concurrency: int = 20):
        """
        Initialize the MetadataService with the factories and pipelines needed
        for processing.
        Args:
            query: The query made on Google Scholar.
            max_concurrency: Maximum number of concurrent fetchers/extractors/enrichers
                to run at the same time. Default is 20.
        """
        self.fetcher_pipeline = FetcherPipeline(max_concurrency)
        self.extraction_pipeline = ExtractionPipeline(max_concurrency)
        self.enrichment_pipeline = EnrichmentPipeline()
        self.export_dir = DOCUMENTS_DIR / query
        self.export_dir.mkdir(parents=True, exist_ok=True)

    async def run(self, article_infos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        The main method to run the metadata service.
        It orchestrates the fetching, extracting, and enriching of metadata
        for a batch of articles.
        Args:
            article_infos: List of dictionaries containing article information.
                Each dictionary should contain 'url', 'domain', and 'id' keys.
        Returns:
            List of dictionaries containing enriched metadata for each article.
        """
        # Phase 1: Fetch all content
        fetcher_responses = await self.fetcher_pipeline.run(article_infos)
        
        # Phase 2: Extract metadata using extraction pipeline
        extractor_responses = await self.extraction_pipeline.run(fetcher_responses)
        
        # Phase 3: Enrich metadata using enrichment pipeline
        enricher_responses = await self.enrichment_pipeline.run(extractor_responses)

        # Return just the metadata (without priorities)
        self.final_metadata = pd.DataFrame([response.metadata for response in enricher_responses])
        self.final_metadata.to_csv(self.export_dir / f"metadata_{int(time.time())}.csv", index=False)
        print(f"Metadata saved to {self.export_dir / f'metadata_{int(time.time())}.csv'}")

        self.responses = [response for response in enricher_responses]