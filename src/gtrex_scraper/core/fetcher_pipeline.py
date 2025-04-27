"""
FetcherPipeline

Manages the fetching of articles in parallel using a semaphore to limit concurrency.
"""

import asyncio
from typing import Any

from gtrex_scraper.fetchers.fetcher_factory import FetcherFactory
from gtrex_scraper.models import FetcherResponse
from gtrex_scraper.utils import setup_logger

logger = setup_logger(__name__)


class FetcherPipeline:
    def __init__(self, max_concurrency: int = 20):
        """
        Initialize the FetcherPipeline.
        
        Args:
            max_concurrency: Maximum number of concurrent fetchers (default: 20)
        """
        self.fetcher_factory = FetcherFactory()
        self.fetcher_semaphore = asyncio.Semaphore(max_concurrency)
    
    async def run(self, article_infos: list[dict[str, Any]]) -> list[FetcherResponse]:
        """
        Run the fetcher pipeline on a list of article info dictionaries.
        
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