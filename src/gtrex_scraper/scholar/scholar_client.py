"""
scholar_client.py

Contains the HTTP client for the Google Scholar Fetcher module.
"""

import asyncio

import httpx
from tqdm import tqdm

from gtrex_scraper.utils import (
    get_oxylabs_proxy,
    setup_logger,
)

from .scholar_models import ScholarPageResponse, ScholarQuery
from .scholar_utils import extract_total_results


class ScholarClient:
    """Client for fetching data from Google Scholar."""
    
    HEADERS = {
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
    }
    
    def __init__(self, use_proxy: bool = True, max_retries: int = 3, 
                 concurrency: int = 10, logger=None):
        """Initialize the client."""
        self.use_proxy = use_proxy
        self.max_retries = max_retries
        self.concurrency = concurrency
        self.logger = logger or setup_logger(__name__)
        self.proxies = get_oxylabs_proxy() if use_proxy else None
        
        if use_proxy and not self.proxies:
            self.logger.warning("Proxy requested but OXYLABS credentials not found. Proceeding without proxy.")
    
    async def execute_query(self, query: ScholarQuery) -> list[ScholarPageResponse]:
        """Execute a Scholar query with pagination and retries."""
        # Get total results for search queries to determine pagination
        total_results = 0
        if query.is_search:
            total_results = await self._get_total_results(query.search_term)
            self.logger.info(f"Found {total_results} results for search term '{query.search_term}'")
            
        # Generate pagination parameters
        param_sets = self._generate_pagination_params(query, total_results)
        if not param_sets:
            self.logger.info(f"No results found for query: {query.search_term or query.cluster_id}")
            return []
            
        # Execute requests with retry logic
        return await self._execute_requests(param_sets)
    
    async def _get_total_results(self, search_term: str) -> int:
        """Get the total number of results for a search query."""
        params = {
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '1',  # Only need first result to get total count
            'q': search_term,
            'start': '1000'  # most accurate number is on the last page
        }
        
        url = 'https://scholar.google.com/scholar'
        
        async with httpx.AsyncClient(
            headers={**self.HEADERS, **{'Connection': 'close'}},
            proxy=self.proxies['http'] if self.proxies else None,
            follow_redirects=True
        ) as client:
            try:
                resp = await client.get(url, params=params)
                if resp.is_success:
                    total = extract_total_results(resp.text)
                    
                    # If no results found on last page, try first page
                    if total == 0:
                        self.logger.info("No results on last page, trying first page...")
                        params['start'] = '0'
                        resp = await client.get(url, params=params)
                        if resp.is_success:
                            total = extract_total_results(resp.text)
                    
                    return total
            except Exception as e:
                self.logger.error(f"Error getting total results for '{search_term}': {e}")
                
        return 0
    
    def _generate_pagination_params(self, query: ScholarQuery, total_results: int = 0) -> list[tuple[dict[str, str], int]]:
        """Generate parameters for pagination with page numbers."""
        params_list = []
        
        # Calculate actual result count
        max_results = query.max_results
        actual_result_count = max_results
        
        if query.is_search and total_results > 0:
            actual_result_count = min(min(total_results, 1000), max_results)
            
        # Calculate number of pages (20 results per page)
        num_pages = (actual_result_count + 19) // 20  # Ceiling division
        
        # Make sure we have at least one page
        num_pages = max(1, num_pages)
        if max_results <= 20:
            num_pages = 1
     
        # Generate parameters for each page
        for page_num in range(num_pages):
            start_index = page_num * 20
            
            # Calculate optimal num value to avoid captchas
            # (num=20 often triggers captchas, so use 21)
            remaining = actual_result_count - start_index
            if remaining <= 0:
                break
                
            results_per_page = 21
            
            # Create page parameters
            page_params = {
                'hl': 'en',
                'as_sdt': '0,5',
                'num': str(results_per_page),
                'start': str(start_index)
            }
            
            # Add type-specific parameters
            if query.is_search:
                page_params['q'] = query.search_term
            else:  # cluster
                page_params['cluster'] = query.cluster_id
            
            # Add any additional parameters from the query
            page_params.update(query.params)
            
            params_list.append((page_params, page_num))
            
        return params_list
    
    async def _execute_requests(self, param_sets: list[tuple[dict[str, str], int]]) -> list[ScholarPageResponse]:
        """Execute multiple requests with retry logic."""
        all_responses = []
        failed_params = []
        
        # Common request settings
        headers = dict(self.HEADERS)
        headers['Connection'] = 'close'  # Ensure proxy rotation
        url = 'https://scholar.google.com/scholar'
        
        # Execute initial requests with concurrency limit
        async with httpx.AsyncClient(
            headers=headers,
            proxy=self.proxies['http'] if self.proxies else None,
            follow_redirects=True,
            timeout=30.0
        ) as client:
            self.logger.info(f"Executing batch of {len(param_sets)} requests with concurrency {self.concurrency}")
            all_responses, failed_params = await self._execute_batch(
                client, url, param_sets, self.concurrency
            )
        
        # Retry failed requests with lower concurrency
        retry_count = 0
        while failed_params and retry_count < self.max_retries:
            retry_count += 1
            self.logger.info(f"Retry attempt {retry_count}/{self.max_retries}: "
                             f"Retrying {len(failed_params)} failed requests...")
            
            # Create a new client with lower concurrency for retries
            async with httpx.AsyncClient(
                headers=headers,
                proxy=self.proxies['http'] if self.proxies else None,
                follow_redirects=True,
                timeout=30.0
            ) as retry_client:
                retry_responses, still_failed = await self._execute_batch(
                    retry_client, url, failed_params, 3,  # Lower concurrency for retries
                    is_retry=True, retry_attempt=retry_count
                )
                
                all_responses.extend(retry_responses)
                failed_params = still_failed
                
                if retry_responses:
                    self.logger.info(f"Successfully retried {len(retry_responses)} requests")
                    
        # Log any remaining failures
        if failed_params:
            self.logger.warning(f"Failed to fetch {len(failed_params)} pages after {self.max_retries} retries")
        
        # Sort responses by page number
        all_responses.sort(key=lambda x: x.page_number)
        return all_responses
    
    async def _execute_batch(self, client, url, param_sets, concurrency, is_retry=False, retry_attempt=0):
        """Execute a batch of requests with a concurrency limit."""
        responses = []
        failed = []
        semaphore = asyncio.Semaphore(concurrency)
        
        async def fetch_with_semaphore(params, page_num):
            async with semaphore:
                try:
                    resp = await client.get(url, params=params)
                    
                    # Check if successful or contains CAPTCHA
                    if not resp.is_success or 'div id="gs_captcha_c">' in resp.text:
                        error_msg = "CAPTCHA detected" if 'div id="gs_captcha_c">' in resp.text else f"HTTP {resp.status_code}"
                        self.logger.warning(f"Request failed ({error_msg}) for page {page_num+1}")
                        return None, (params, page_num)
                    
                    # Create response object
                    return ScholarPageResponse(
                        html=resp.text,
                        url=str(resp.url),
                        page_number=page_num
                    ), None
                    
                except Exception as e:
                    self.logger.error(f"Error fetching URL for page {page_num+1}: {e}")
                    return None, (params, page_num)
        
        # Create progress bar
        desc = f"Retry attempt {retry_attempt}/{self.max_retries}" if is_retry else "Fetching results"
        progress_bar = tqdm(total=len(param_sets), desc=desc, colour="green")
        
        # Create tasks for all requests
        tasks = []
        for params, page_num in param_sets:
            tasks.append(fetch_with_semaphore(params, page_num))
        
        # Execute all tasks concurrently
        for future in asyncio.as_completed(tasks):
            response, failure = await future
            if response:
                responses.append(response)
            if failure:
                failed.append(failure)
            progress_bar.update(1)
        
        # Close progress bar
        progress_bar.close()
        
        return responses, failed
