"""
scholar_service.py

Main service class for the Google Scholar Fetcher module.
"""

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
    
    async def search(self, query: str, max_results: int = 1000, query_type: str = "search") -> ResultCollection:
        """
        Search Google Scholar for papers matching the query, citation cluster ID, or full URL.
        
        Args:
            query: Search term, cluster ID, or full Google Scholar URL
            max_results: Maximum number of results to fetch (default: 1000)
            query_type: "search" or "cluster" — ignored if query is a URL
            
        Returns:
            ResultCollection containing the search results
        """
        if not query:
            print("Query cannot be empty. Please make sure to provide a valid query.")
            return
        # Detect if query is a URL
        if query.startswith("http://") or query.startswith("https://"):
            scholar_query = ScholarQuery.from_url(query)
            self.logger.info(f"Parsed URL into query: {scholar_query.query} of type '{scholar_query.type}'")
        else:
            scholar_query = ScholarQuery(query=query, type=query_type, max_results=max_results)
        
        self.logger.info(f"Searching for '{query}' with max_results={max_results} as type '{scholar_query.type}'")

        responses = await self.client.execute_query(scholar_query)
        results = self.parser.parse_responses(responses)

        self.logger.info(f"Found {len(results.results)} results for '{query}'")

        query_name = scholar_query.query
        self.results[query_name] = results
        csv_path = results.to_csv()
        self.logger.info(f"Exported results to {csv_path}")
        print(f"Exported results to {csv_path}")
