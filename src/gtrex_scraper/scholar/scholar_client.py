"""
scholar_client.py

Contains the HTTP client for the Google Scholar Fetcher module.
"""

import asyncio

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed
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
        self.proxies = get_oxylabs_proxy().get("http") if use_proxy else None
        
        if use_proxy and not self.proxies:
            self.logger.warning("Proxy requested but OXYLABS credentials not found. Proceeding without proxy.")
    
    async def execute_query(self, query: ScholarQuery) -> list[ScholarPageResponse]:
        """Execute a Scholar query with pagination and retries."""
        total_results = 0
        if query.is_search:
            total_results = await self._get_total_results(query.query)
            self.logger.info(f"Found {total_results} results for search term '{query.query}'")

        param_sets = query.generate_pagination_params(total_results=total_results)
        
        if not param_sets:
            self.logger.info(f"No results found for query: {query.query}")
            return []
            
        return await self._execute_requests(param_sets, query=query)

    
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
    
    async def _execute_requests(self, param_sets: list[tuple[dict[str, str], int]], query: ScholarQuery) -> list[ScholarPageResponse]:
        """Execute multiple requests with retry logic."""
        headers = dict(self.HEADERS)
        headers['Connection'] = 'close'
        url = 'https://scholar.google.com/scholar'

        async with httpx.AsyncClient(
            headers=headers,
            proxy=self.proxies['http'] if self.proxies else None,
            follow_redirects=True,
            timeout=30.0
        ) as client:
            self.logger.info(f"Executing batch of {len(param_sets)} requests with concurrency {self.concurrency}")
            all_responses, _ = await self._execute_batch(
                client, url, param_sets, query, self.concurrency
            )

        all_responses.sort(key=lambda x: x.page_number)
        return all_responses

    async def _execute_batch(self, client, url, param_sets, query: ScholarQuery, concurrency):
        """Execute a batch of requests with a concurrency limit."""
        responses = []
        failed = []
        semaphore = asyncio.Semaphore(concurrency)

        @retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_fixed(2),  # 2 second wait between retries; you can adjust
            retry=retry_if_exception_type(Exception)
        )
        async def fetch_with_semaphore(params, page_num):
            async with semaphore:
                try:
                    resp = await client.get(url, params=params)

                    if not resp.is_success or 'div id="gs_captcha_c">' in resp.text:
                        error_msg = "CAPTCHA detected" if 'div id="gs_captcha_c">' in resp.text else f"HTTP {resp.status_code}"
                        raise Exception(f"Fetch failed ({error_msg}) for page {page_num+1}")

                    return ScholarPageResponse(
                        html=resp.text,
                        url=str(resp.url),
                        page_number=page_num,
                        query=query,
                    )

                except Exception as e:
                    self.logger.error(f"Error fetching page {page_num+1}: {e}")
                    raise  # important: re-raise so tenacity can retry

        desc = f"Fetching {len(param_sets)} pages"
        progress_bar = tqdm(total=len(param_sets), desc=desc, colour="green")

        tasks = [fetch_with_semaphore(params, page_num) for params, page_num in param_sets]

        for future in asyncio.as_completed(tasks):
            try:
                response = await future
                if response:
                    responses.append(response)
            except Exception as e:
                self.logger.error(f"Final failure after retries: {e}")
                # Optional: collect failed params if needed
                # failed.append((params, page_num))
            
            progress_bar.update(1)

        progress_bar.close()

        return responses, failed