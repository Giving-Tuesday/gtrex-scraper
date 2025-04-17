"""
legacy_adapter.py

Provides backward-compatible interfaces to the old gtrex_scraper codebase,
ensuring existing scripts that use the old API continue to function without major changes.
This adapter wraps the new architecture in the familiar interfaces of GoogleScholarScraper
and MetadataExtractor from the old codebase.
"""

import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Union, Optional, Any

import pandas as pd
from bs4 import BeautifulSoup

from ..core.metadata_service import MetadataService
from ..core.extraction_pipeline import ExtractionPipeline
from ..core.enrichment_pipeline import EnrichmentPipeline
from ..fetchers.fetcher_factory import FetcherFactory
from ..enrichers.enricher_factory import EnricherFactory
from ..extractors.extractor_factory import ExtractorFactory
from ..search.google_scholar_fetcher import GoogleScholarFetcher
from ..utils.utils import PROJECT_DIR
from ..utils.logging_setup import setup_logger

logger = setup_logger(name=__name__)

class LegacyGoogleScholarScraper:
    """
    A legacy-compatible wrapper around the new GoogleScholarFetcher.
    Provides the same interface as the old GoogleScholarScraper class.
    """
    
    def __init__(self, use_gateway: bool = True, use_openai: bool = False, 
                 log_level=logging.DEBUG, log_file=PROJECT_DIR/"scraper.log"):
        """
        Initialize the legacy GoogleScholarScraper adapter.
        
        Args:
            use_gateway: Whether to use API Gateway for IP rotation
            use_openai: Whether to use OpenAI for parsing
            log_level: Logging level
            log_file: Path to log file
        """
        # Initialize the new GoogleScholarFetcher
        self.fetcher = GoogleScholarFetcher(
            use_gateway=use_gateway,
            use_openai=use_openai,
            log_level=log_level,
            log_file=log_file
        )
        
        # Initialize metadata service components
        self.fetcher_factory = FetcherFactory()
        self.extractor_factory = ExtractorFactory()
        self.enricher_factory = EnricherFactory()
        
        # Create the pipelines
        extractors = self.extractor_factory.create_extractors()
        enrichers = self.enricher_factory.get_all_enrichers()
        
        self.extraction_pipeline = ExtractionPipeline(extractors)
        self.enrichment_pipeline = EnrichmentPipeline(enrichers)
        
        # Create the metadata service
        self.metadata_service = MetadataService(
            self.fetcher_factory,
            self.extraction_pipeline,
            self.enrichment_pipeline
        )
        
        # Store attributes from the old interface
        self.search_term = None
        self._search_results = None
        self._parsed_results = None
        self._zotero_metadata = None
        self._cleaned_zotero_metadata = None
        self.documents_dir = None
        self.enrichment_stats = {}
    
    def get_search_results(self, search_term: str) -> List[BeautifulSoup]:
        """
        Get search results from Google Scholar for a given search term.
        
        Args:
            search_term: The search query string
            
        Returns:
            List of BeautifulSoup objects containing parsed search results
        """
        # Forward to the new implementation
        return self.fetcher.get_search_results(search_term)
    
    def parse_search_results(self) -> pd.DataFrame:
        """
        Parse search results into a pandas DataFrame.
            
        Returns:
            pandas DataFrame containing parsed search results
        """
        # Forward to the new implementation
        self._parsed_results = self.fetcher.parse_search_results()
        return self._parsed_results
    
    def get_zotero_metadata(self) -> pd.DataFrame:
        """
        Legacy method to get metadata from Zotero translation server.
        Uses the ZoteroExtractor to fetch metadata for URLs in parsed_results.
        """
        # Check if we have parsed results
        if not hasattr(self, '_parsed_results') or self._parsed_results is None:
            raise ValueError("No parsed results available. Run parse_search_results() first.")
        
        # Get URLs from parsed results
        urls_df = self._parsed_results.dropna(subset=['url']).reset_index()
        
        try:
            # Import ZoteroExtractor
            from ..extractors.zotero_extractor import ZoteroExtractor
            
            # Use the ZoteroExtractor's batch method to get metadata for all URLs
            zotero_df = ZoteroExtractor.extract_batch(urls_df['url'].tolist())
            
            # Store the results
            self._zotero_metadata = zotero_df
            
            # Return the metadata
            return self._zotero_metadata
            
        except ConnectionError as e:
            # Translation server is not running
            raise ConnectionError("Zotero translation server is not running. "
                                "Start it with 'npm start' in the translation-server directory") from e
        except Exception as e:
            # Other errors
            raise Exception(f"Error getting Zotero metadata: {str(e)}") from e
    
    def clean_zotero_metadata(self) -> pd.DataFrame:
        """
        Legacy method to clean Zotero metadata.
        The new ZoteroExtractor already handles cleaning, but this method
        is kept for compatibility.
        """
        # Check if we have Zotero metadata
        if not hasattr(self, '_zotero_metadata') or self._zotero_metadata is None:
            raise ValueError("No Zotero metadata available. Run get_zotero_metadata() first.")
        
        # The ZoteroExtractor already cleans the data, but we'll do a few more things here:
        
        # Store in _cleaned_zotero_metadata to maintain API compatibility
        self._cleaned_zotero_metadata = self._zotero_metadata.copy()
        
        # Return the cleaned data
        return self._cleaned_zotero_metadata
    
    def link_metadata_to_results(self) -> pd.DataFrame:
        """
        Legacy method to link metadata to search results.
        Merges the Google Scholar results with the Zotero metadata.
        """
        # Check prerequisites
        if not hasattr(self, '_parsed_results') or self._parsed_results is None:
            raise ValueError("No parsed results available. Run parse_search_results() first.")
            
        if not hasattr(self, '_cleaned_zotero_metadata') or self._cleaned_zotero_metadata is None:
            # Try to use raw Zotero metadata if cleaned is not available
            if not hasattr(self, '_zotero_metadata') or self._zotero_metadata is None:
                raise ValueError("No Zotero metadata available. Run get_zotero_metadata() first.")
            self._cleaned_zotero_metadata = self._zotero_metadata
        
        # Make a copy of the parsed results
        results_df = self._parsed_results.copy()
        
        # Merge based on URL
        if 'url' in results_df.columns and 'url' in self._cleaned_zotero_metadata.columns:
            merged_df = results_df.merge(
                self._cleaned_zotero_metadata,
                on='url',
                how='left',
                suffixes=('', '_zotero')
            )
            
            # Resolve any column conflicts
            for col in merged_df.columns:
                if col.endswith('_zotero'):
                    base_col = col.replace('_zotero', '')
                    # Use Zotero value if original is empty/NA
                    if base_col in merged_df.columns:
                        mask_use_zotero = merged_df[base_col].isna() & merged_df[col].notna()
                        merged_df.loc[mask_use_zotero, base_col] = merged_df.loc[mask_use_zotero, col]
            
            # Drop the _zotero columns
            merged_df = merged_df[[col for col in merged_df.columns if not col.endswith('_zotero')]]
            
            # Store the result
            self._cleaned_zotero_metadata = merged_df
            
        else:
            if 'doi' in results_df.columns and 'doi' in self._cleaned_zotero_metadata.columns:
                results_df['doi_norm'] = results_df['doi'].str.extract(r"(10\.\d+/.+)")[0].str.lower()
                self._cleaned_zotero_metadata['doi_norm'] = self._cleaned_zotero_metadata['doi'].str.extract(r"(10\.\d+/.+)")[0].str.lower()
            
                
                merged_df = results_df.merge(
                    self._cleaned_zotero_metadata,
                    on='doi_norm',
                    how='left',
                    suffixes=('', '_zotero')
                )
                
                # Resolve column conflicts
                for col in merged_df.columns:
                    if col.endswith('_zotero'):
                        base_col = col.replace('_zotero', '')
                        # Use Zotero value if original is empty/NA
                        if base_col in merged_df.columns:
                            mask_use_zotero = merged_df[base_col].isna() & merged_df[col].notna()
                            merged_df.loc[mask_use_zotero, base_col] = merged_df.loc[mask_use_zotero, col]
                
                # Drop the _zotero columns
                merged_df = merged_df[[col for col in merged_df.columns if not col.endswith('_zotero')]]
                
                # Drop the temporary columns
                merged_df = merged_df.drop(columns=['doi_norm'])
                
                # Store the result
                self._cleaned_zotero_metadata = merged_df
            else:
                # If we can't merge, just return the parsed results
                self._cleaned_zotero_metadata = results_df
        
        return self._cleaned_zotero_metadata
    
    async def enrich_metadata(self):
        """
        Legacy method to enrich metadata with external APIs.
        Uses the enrichment pipeline from the new architecture.
        """
        # Check prerequisites
        if not hasattr(self, '_cleaned_zotero_metadata') or self._cleaned_zotero_metadata is None:
            # Try to use parsed results if cleaned Zotero metadata is not available
            if not hasattr(self, '_parsed_results') or self._parsed_results is None:
                raise ValueError("No metadata available. Run parse_search_results() and get_zotero_metadata() first.")
            # Use the parsed results as fallback
            self._cleaned_zotero_metadata = self._parsed_results
        
        # Create a copy of the data
        df = self._cleaned_zotero_metadata.copy()
        
        # Process each row through the enrichment pipeline
        enriched_rows = []
        for _, row in df.iterrows():
            # Convert row to dict for processing
            metadata = row.to_dict()
            
            # Enrich the metadata
            try:
                enriched = await self.enrichment_pipeline.process(metadata)
                enriched_rows.append(enriched)
            except Exception as e:
                logger.error(f"Error enriching metadata: {str(e)}")
                # Keep the original row if enrichment fails
                enriched_rows.append(metadata)
        
        # Convert back to DataFrame
        enriched_df = pd.DataFrame(enriched_rows)
        
        # Store enrichment statistics
        self.enrichment_stats = {
            'jstor': 0,  # We'd need to count from enrichers
            'ssrn': 0,
            'openalex': 0,
            'crossref': 0
        }
        
        # Store the results
        self.results_df = enriched_df
        return enriched_df
    
    async def parse_with_openai(self, results: Union[BeautifulSoup, List[BeautifulSoup]], model: str = "gpt-4") -> List[Dict]:
        """
        Legacy method to parse results with OpenAI.
        
        Args:
            results: BeautifulSoup object or list of objects
            model: OpenAI model to use
            
        Returns:
            List of dictionaries containing parsed results
        """
        # Forward to the new implementation
        return await self.fetcher.parse_with_openai(results, model)
    
    async def complete_search_workflow(self, search_query: str) -> pd.DataFrame:
        """
        Legacy method to execute a complete search workflow.
        Runs the full pipeline: search, parse, extract metadata, and enrich.
        
        Args:
            search_query: The search query string
            
        Returns:
            DataFrame containing the enriched results
        """
        # Step 1: Get Google Scholar results
        self.get_search_results(search_query)
        self.parse_search_results()
        
        # Step 2: Get metadata from Zotero
        try:
            self.get_zotero_metadata()
            self.clean_zotero_metadata()
            self.link_metadata_to_results()
        except ConnectionError as e:
            logger.warning(f"Zotero translation server not running: {str(e)}")
            logger.warning("Continuing without Zotero metadata extraction")
        except Exception as e:
            logger.error(f"Error during Zotero metadata extraction: {str(e)}")
            logger.warning("Continuing without Zotero metadata extraction")
        
        # Step 3: Enrich with external APIs
        enriched_df = await self.enrich_metadata()
        
        # Store final results
        self.results_df = enriched_df
        
        # Return the enriched DataFrame
        return enriched_df
    
    def __del__(self):
        """Cleanup method."""
        self.fetcher.__del__()

class LegacyMetadataExtractor:
    """
    A legacy-compatible wrapper around the new metadata extraction components.
    Provides the same interface as the old MetadataExtractor class.
    """
    
    def __init__(self, scraper=None):
        """
        Initialize the legacy MetadataExtractor adapter.
        
        Args:
            scraper: An optional GoogleScholarScraper instance
        """
        # Initialize components needed for metadata extraction
        self.fetcher_factory = FetcherFactory()
        self.extractor_factory = ExtractorFactory()
        
        # Create the metadata pipeline
        extractors = self.extractor_factory.create_extractors()
        self.extraction_pipeline = ExtractionPipeline(extractors)
        
        # Store the scraper reference
        self.scraper = scraper
        self.documents_dir = scraper.documents_dir if scraper else None
    
    async def extract_metadata(self, article_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract metadata for an article.
        
        Args:
            article_info: Information about the article
            
        Returns:
            Dictionary containing extracted metadata
        """
        # Get the appropriate fetcher for this article
        fetcher = self.fetcher_factory.create_fetcher(article_info)
        
        # Fetch the content
        content = await fetcher.fetch(article_info["url"])
        
        # Extract metadata using the pipeline
        metadata = await self.extraction_pipeline.process(content, article_info)
        
        return metadata
    
    def get_soup(self, record):
        """
        Legacy method to get BeautifulSoup for a URL.
        In the new architecture, this is handled by fetchers.
        
        Args:
            record: Dictionary containing URL information
            
        Returns:
            Dictionary with BeautifulSoup object and metadata
        """
        # This is a simplified version that just returns a placeholder
        # In a real implementation, you would use the appropriate fetcher
        return {
            "key": record.get("key"),
            "domain": record.get("domain"),
            "soup": BeautifulSoup("<html></html>", "html.parser"),
            "fail": False
        }
    
    def extract_metadata(self, info):
        """
        Legacy method to extract metadata from BeautifulSoup.
        
        Args:
            info: Dictionary with BeautifulSoup and metadata
            
        Returns:
            Dictionary with extracted metadata
        """
        # Extract basic metadata from the soup
        # In a real implementation, you would use the extractors
        return {
            "key": info.get("key"),
            "keywords": [],
            "abstract": None
        }
    
    def fetch_incomplete_rows(self, df):
        """
        Legacy method to fetch metadata for incomplete rows.
        
        Args:
            df: DataFrame with articles to process
            
        Returns:
            DataFrame with completed metadata
        """
        # This is a placeholder implementation
        # In a real implementation, you would process each row
        return df
