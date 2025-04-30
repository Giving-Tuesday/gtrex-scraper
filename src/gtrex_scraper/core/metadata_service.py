"""
MetadataService

Core facade that coordinates fetching, extracting, and enriching metadata.
Provides a simple interface for users to request metadata extraction
without needing direct knowledge of how fetchers, extractors, or enrichers work.
"""

import time
from pathlib import Path
from typing import Any

import pandas as pd

from gtrex_scraper.core import EnrichmentPipeline, ExtractionPipeline, FetcherPipeline
from gtrex_scraper.utils import DOCUMENTS_DIR


class MetadataService:
    def __init__(self, max_concurrency: int = 20, use_proxy: bool = True):
        """
        Initialize the MetadataService with the factories and pipelines needed
        for processing.
        Args:
            max_concurrency: Maximum number of concurrent fetchers/extractors/enrichers
                to run at the same time. Default is 20.
            use_proxy: Whether to use a proxy for fetching. Default is True.
        """
        self.fetcher_pipeline = FetcherPipeline(max_concurrency, use_proxy)
        self.extraction_pipeline = ExtractionPipeline(max_concurrency)
        self.enrichment_pipeline = EnrichmentPipeline()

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
        export_dir = Path(article_infos[0].get("directory", ""))
        # Phase 1: Fetch all content
        self.fetcher_responses = await self.fetcher_pipeline.run(article_infos)
        
        # Phase 2: Extract metadata using extraction pipeline
        self.extractor_responses = await self.extraction_pipeline.run(self.fetcher_responses)
        
        # Phase 3: Enrich metadata using enrichment pipeline
        self.enricher_responses = await self.enrichment_pipeline.run(self.extractor_responses)

        # Return just the metadata (without priorities)
        self.final_metadata = pd.DataFrame([response.metadata for response in self.enricher_responses])
        self.final_metadata.to_csv(export_dir / f"metadata_{int(time.time())}.csv", index=False)
        print(f"Metadata saved to {(export_dir / f'metadata_{int(time.time())}.csv').relative_to(DOCUMENTS_DIR)}")

        self.responses = [response for response in self.enricher_responses]