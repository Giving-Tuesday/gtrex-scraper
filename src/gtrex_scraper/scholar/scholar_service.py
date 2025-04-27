"""
scholar_service.py

Main service class for the Google Scholar Fetcher module.
"""

import time
from pathlib import Path

from gtrex_scraper.utils import (
    PROJECT_DIR,
    setup_logger,
)

from .scholar_client import ScholarClient
from .scholar_models import ResultCollection, ScholarQuery
from .scholar_utils import ResultParser


class ScholarService:
    """Main service for Google Scholar interactions."""
    
    def __init__(self, use_proxy: bool = True, max_retries: int = 3, 
                 concurrency: int = 10, export_dir: str | None = None, logger=None):
        """
        Initialize the Scholar service.
        
        Args:
            use_proxy: Whether to use a proxy for requests
            max_retries: Number of retries for failed requests
            concurrency: Maximum number of concurrent requests
            export_dir: Base directory for exports (default: PROJECT_DIR / "documents")
            logger: Optional custom logger
        """
        self.logger = logger or setup_logger(__name__)
        self.client = ScholarClient(use_proxy, max_retries, concurrency, self.logger)
        self.parser = ResultParser()
        self.export_dir = Path(export_dir) if export_dir else PROJECT_DIR / "documents"
        self.results = {}
    
    async def search(self, query: str, max_results: int = 1000) -> ResultCollection:
        """
        Search Google Scholar for papers matching the query and automatically export results.
        
        Args:
            query: The search query string
            max_results: Maximum number of results to fetch (default: 1000)
            
        Returns:
            ResultCollection containing the search results
        """
        scholar_query = ScholarQuery(search_term=query, max_results=max_results)
        self.logger.info(f"Searching for '{query}' with max_results={max_results}")
        
        responses = await self.client.execute_query(scholar_query)
        results = self.parser.parse_responses(responses, scholar_query)
        
        self.logger.info(f"Found {len(results.results)} results for '{query}'")

        self.results[query] = results
        
        # Always export results
        await self.export_results(results, query)
    
    async def get_citation_cluster(self, cluster_id: str, max_results: int = 100) -> ResultCollection:
        """
        Get papers citing a paper with the given cluster ID and automatically export results.
        
        Args:
            cluster_id: The citation cluster ID
            max_results: Maximum number of results to fetch (default: 100)
            
        Returns:
            ResultCollection containing the citation results
        """
        scholar_query = ScholarQuery(cluster_id=cluster_id, max_results=max_results)
        self.logger.info(f"Getting citation cluster '{cluster_id}' with max_results={max_results}")
        
        responses = await self.client.execute_query(scholar_query)
        results = self.parser.parse_responses(responses, scholar_query)
        
        self.logger.info(f"Found {len(results.results)} papers citing cluster '{cluster_id}'")
        
        # Always export results
        await self.export_results(results, f"cluster_{cluster_id}")
        
        return results
    
    async def get_from_url(self, url: str) -> ResultCollection:
        """
        Get results from a Google Scholar URL and automatically export results.
        
        Args:
            url: The complete Google Scholar URL (either search or cluster)
            
        Returns:
            ResultCollection containing the results
        """
        scholar_query = ScholarQuery.from_url(url)
        self.logger.info(f"Fetching results from URL: {url}")
        
        responses = await self.client.execute_query(scholar_query)
        results = self.parser.parse_responses(responses, scholar_query)
        
        self.logger.info(f"Found {len(results.results)} results from URL")
        
        # Generate a query name based on the URL
        query_name = "url_query"
        if scholar_query.is_search and scholar_query.search_term:
            query_name = scholar_query.search_term
        elif scholar_query.is_cluster and scholar_query.cluster_id:
            query_name = f"cluster_{scholar_query.cluster_id}"
            
        # Always export results
        await self.export_results(results, query_name)
        
        return results
    
    async def export_results(self, results: ResultCollection, query_name: str) -> str:
        """
        Export results to a CSV file in a query-specific directory.
        
        Args:
            results: The ResultCollection to export
            query_name: Name to use for the folder and filename
            
        Returns:
            Path to the saved CSV file
        """
        # Create a sanitized query slug for the folder name
        query_slug = query_name.replace(' ', '_').replace('/', '_').replace('\\', '_')
        
        # Generate timestamp for the filename
        timestamp = int(time.time())
        filename = f"{query_slug}_{timestamp}.csv"
        
        # Ensure directory exists
        output_dir = self.export_dir / query_slug
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save to CSV
        csv_path = output_dir / filename
        results.to_csv(str(csv_path))
        
        self.logger.info(f"Exported results to {csv_path}")
        print(f"Exported results to {csv_path}")
        return str(csv_path)