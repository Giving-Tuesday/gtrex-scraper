"""
FetcherPipeline

Manages the fetching of articles in parallel using a semaphore to limit concurrency.
"""

import asyncio
import os
from collections import defaultdict
from typing import Any

from gtrex_scraper.fetchers import CachingFetcherFactory, FastPlaywrightFetcher
from gtrex_scraper.models import FetcherResponse
from gtrex_scraper.utils import extract_domain, setup_logger

logger = setup_logger(__name__)


class FetcherPipeline:
    def __init__(self, max_concurrency: int = 20, use_proxy: bool = True):
        """
        Initialize the FetcherPipeline.
        
        Args:
            max_concurrency: Maximum number of concurrent fetchers (default: 20)
            use_proxy: Whether to use a proxy for fetching
        """
        self.fetcher_factory = CachingFetcherFactory(use_proxy=use_proxy)
        self.fetcher_semaphore = asyncio.Semaphore(max_concurrency)
    
    async def run(self, article_infos: list[dict[str, Any]]) -> list[FetcherResponse]:
        """
        Run the fetcher pipeline on a list of article info dictionaries.
        
        Args:
            article_infos: List of article info dictionaries
            
        Returns:
            List of FetcherResponse objects
        """
        # Use the optimized domain-based batching
        return await self.run_with_domain_optimization(article_infos)
    

    async def run_with_domain_optimization(self, article_infos: list[dict[str, Any]]) -> list[FetcherResponse]:
        """Optimized implementation with proper back-pressure and concurrency control."""
        if not article_infos:
            return []
        
        # Group article infos by domain (with copies to avoid mutating the originals)
        domain_groups = defaultdict(list)
        for i, original_info in enumerate(article_infos):
            # Create a copy to avoid mutating the original
            article_info = original_info.copy()
            # Add sequence number to preserve original order
            article_info["_seq"] = i
            
            url = article_info.get("url", "")
            domain = extract_domain(url) if url else "unknown"
            domain_groups[domain].append(article_info)
        
        total_urls = len(article_infos)
        logger.info(f"Processing {total_urls} URLs across {len(domain_groups)} domains")
        
        # Create work queues with appropriate sizes
        max_concurrency = self.fetcher_semaphore._value

        url_queue = asyncio.Queue(maxsize=max_concurrency * 2)  # Work queue for individual URLs
        results_queue = asyncio.Queue(maxsize=max_concurrency * 2)  # Completed results
        
        # Semaphore to limit concurrent domain processing
        domain_semaphore = asyncio.Semaphore(max_concurrency)
        
        # Results collector
        all_responses = []
        
        # Worker for processing individual URLs
        async def url_worker():
            while True:
                try:
                    info = await url_queue.get()
                    try:
                        fetcher = self.fetcher_factory.create_fetcher(info)
                        # Allow cancellation to propagate through fetch
                        response = await fetcher.fetch(info)
                        await results_queue.put(response)
                    except asyncio.CancelledError:
                        # Propagate cancellation
                        raise
                    except Exception as e:
                        logger.error(f"Error processing URL {info.get('url', 'unknown')}: {e}")
                        # Create error response so we maintain accounting
                        if hasattr(fetcher, 'create_response'):
                            error_response = fetcher.create_response(
                                content_type="error",
                                article_metadata=info,
                                errors=[f"Error fetching: {str(e)}"]
                            )
                            await results_queue.put(error_response)
                    finally:
                        url_queue.task_done()
                except asyncio.CancelledError:
                    break
        
        # Results collector worker
        async def collector():
            try:
                while True:
                    response = await results_queue.get()
                    all_responses.append(response)
                    results_queue.task_done()
            except asyncio.CancelledError:
                # No task_done() call here - it would be wrong if we're cancelled
                # before retrieving an item
                pass
        
        # Domain processor - handles first URL and queues remaining URLs
        async def process_domain(domain: str, domain_infos: list[dict[str, Any]]):
            try:
                async with domain_semaphore:  # Limit concurrent domain processing
                    if not domain_infos:
                        return
                    
                    first_info = domain_infos[0]
                    remaining_infos = domain_infos[1:]
                    
                    # Process first URL to learn best fetcher
                    logger.info(f"Processing first URL from domain: {domain}")
                    try:
                        fetcher = self.fetcher_factory.create_fetcher(first_info)
                        response = await fetcher.fetch(first_info)
                        await results_queue.put(response)
                        
                        # Now handle remaining URLs
                        if remaining_infos:
                            # Check if bulk fetching is possible
                            fast_fetcher = FastPlaywrightFetcher()
                            if fast_fetcher.can_fetch(remaining_infos[0]):
                                logger.info(f"Using bulk fetch for {len(remaining_infos)} URLs from {domain}")
                                try:
                                    # Extract URLs if needed by the method signature
                                    urls = [info.get("url") for info in remaining_infos]
                                    
                                    # Call with parameters matching the actual implementation
                                    # Verify this matches your FastPlaywrightFetcher.bulk_fetch signature:
                                    successful_responses, failed_metadatas = await FastPlaywrightFetcher.bulk_fetch(
                                        urls, remaining_infos)
                                    
                                    # Queue successful responses
                                    for response in successful_responses:
                                        await results_queue.put(response)
                                    
                                    # Queue failed URLs for individual processing
                                    if failed_metadatas:
                                        logger.info(f"Retrying {len(failed_metadatas)} failed bulk fetches with full fetchers")
                                        for info in failed_metadatas:
                                            await url_queue.put(info)
                                except Exception as e:
                                    logger.error(f"Error in bulk fetch for {domain}: {e}")
                                    # If bulk fetch fails, process individually
                                    for info in remaining_infos:
                                        await url_queue.put(info)
                            else:
                                # Process individually
                                logger.info(f"Processing {len(remaining_infos)} remaining URLs from {domain}")
                                for info in remaining_infos:
                                    await url_queue.put(info)
                    except asyncio.CancelledError:
                        # Propagate cancellation
                        raise
                    except Exception as e:
                        logger.error(f"Error processing first URL for {domain}: {e}")
                        # Even if first URL fails, still process remaining URLs
                        for info in remaining_infos:
                            await url_queue.put(info)
                        
                        # Create error response for first URL so we maintain accounting
                        if 'fetcher' in locals() and hasattr(fetcher, 'create_response'):
                            error_response = fetcher.create_response(
                                content_type="error",
                                article_metadata=first_info,
                                errors=[f"Error fetching: {str(e)}"]
                            )
                            await results_queue.put(error_response)
            except asyncio.CancelledError:
                # Propagate cancellation
                raise
            except Exception as e:
                logger.error(f"Unexpected error processing domain {domain}: {e}")
        
        # Start workers and domain processing
        worker_tasks = []
        
        # Start URL workers (fixed pool) - ensure at least 1 worker
        worker_count = max(1, min(os.cpu_count() or 4, max_concurrency // 2))
        for _ in range(worker_count):
            task = asyncio.create_task(url_worker())
            worker_tasks.append(task)
        
        # Start collector
        collector_task = asyncio.create_task(collector())
        
        # Start domain processing (task per domain)
        domain_tasks = []
        for domain, infos in domain_groups.items():
            task = asyncio.create_task(process_domain(domain, infos))
            domain_tasks.append(task)
        
        # Wait for all domain processing to complete
        domain_results = await asyncio.gather(*domain_tasks, return_exceptions=True)
        
        # Log any exceptions from domain tasks
        for i, result in enumerate(domain_results):
            if isinstance(result, Exception):
                logger.error(f"Domain task {i} failed with exception: {result}")
        
        # Wait for all queued URLs to be processed
        await url_queue.join()
        
        # Wait for all results to be collected
        await results_queue.join()
        
        # Cancel workers and collector
        for task in worker_tasks:
            task.cancel()
        collector_task.cancel()
        
        # Wait for all tasks to complete (using gather with exceptions to prevent raised exceptions)
        await asyncio.gather(*worker_tasks, collector_task, return_exceptions=True)
        
        # Sort responses by original sequence if needed
        if all_responses and "_seq" in article_infos[0]:
            all_responses.sort(key=lambda r: r.article_metadata.get("_seq", 0) if hasattr(r, "article_metadata") else 0)
            
            # Remove sequence numbers to keep the metadata clean
            for response in all_responses:
                if hasattr(response, "article_metadata") and "_seq" in response.article_metadata:
                    del response.article_metadata["_seq"]
        
        return all_responses

    
    
    async def _process_batch(self, batch: list[dict[str, Any]]) -> list[FetcherResponse]:
        """
        Process a batch of article infos.
        
        Args:
            batch: List of article info dictionaries
            
        Returns:
            List of FetcherResponse objects
        """
        fetch_tasks = []
        
        for article_info in batch:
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
                url = article_info.get('url', 'unknown URL')
                logger.error(f"Error fetching {url}: {e}")
                
                # Create a standardized error response instead of raising the exception
                if hasattr(fetcher, 'create_response'):
                    return fetcher.create_response(
                        content_type="error",
                        article_metadata=article_info,
                        errors=[f"Error fetching {url}: {str(e)}"]
                    )
                # If the fetcher doesn't have create_response (shouldn't happen), re-raise
                raise
