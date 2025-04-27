"""
google_scholar_fetcher.py

A specialized fetcher for Google Scholar search results.
This handles the specific logic for searching Google Scholar
and parsing the search results.
"""

import asyncio
import logging
import re
import time
from urllib.parse import parse_qs, unquote, urlparse

import httpx
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup, SoupStrainer
from titlecase import titlecase
from tqdm import tqdm

from gtrex_scraper.utils import (
    PROJECT_DIR,
    SearchTermFilter,
    configure_third_party_loggers,
    extract_doi,
    extract_domain,
    get_oxylabs_proxy,
    setup_logger,
)

# Configure logging
configure_third_party_loggers()
logger = setup_logger(name=__name__)

class GoogleScholarFetcher:
    """
    A specialized fetcher for Google Scholar search results.
    Handles the search logic, results parsing, and metadata extraction.
    
    This class uses HTTPX with async/await patterns to make parallel requests
    with proxy rotation for better performance and to avoid rate limiting.
    It provides methods for fetching search results, cluster results, and
    parsing them into a pandas DataFrame.
    """
    
    ARTICLE_CITATION_ID_DATA_CLK_PAT = re.compile(r"&d=(\d+)")
    ARTICLE_CITATION_ID_PAT = re.compile(r'href="/scholar\?cites=(\d+)')
    AUTHOR_CITATION_ID_PAT = re.compile(r"/citations\?user=(.*?)&")
    NUM_RESULTS_PAT = re.compile(r"(\d{1,3}(?:[.,]\d{3})*) results")
    URL = 'https://scholar.google.com/scholar'
    HEADERS = {
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
    }
    STRAINER = SoupStrainer("div", id='gs_res_ccl')

    
    def __init__(self, use_proxy: bool = True, max_retries: int = 3,
                 log_level=logging.DEBUG, log_file=PROJECT_DIR/"scraper.log"):
        """
        Initialize the Google Scholar fetcher.
        
        Args:
            use_proxy: Whether to use a proxy for requests. When enabled, uses Oxylabs
                      proxies with automatic rotation to avoid rate limiting.
            max_retries: Number of retries to use on failed Google Scholar requests.
                        Failed requests include those that return a CAPTCHA.
            log_level: Logging level
            log_file: Path to log file
        """
        if log_level != logging.DEBUG or log_file != PROJECT_DIR/"scraper.log":
            global logger
            logger = setup_logger(name=__name__, log_level=log_level, log_file=log_file)
        
        self.search_term_filter = SearchTermFilter(search_term='N/A')
        logger.addFilter(self.search_term_filter)
        
        # Store total results to avoid multiple API calls
        self._total_results = None

        self.proxies = None
        if use_proxy:
            self.proxies = get_oxylabs_proxy()
            if not self.proxies:
                raise OSError("OXYLABS_USERNAME and OXYLABS_PASSWORD environment variables are required but not set")
            
        self.max_retries = max_retries
        self.search_term = None
        self.cluster_id = None
        self.request_type = None  # 'search' or 'cluster'
        self._search_results = None
        self._parsed_results = None
        self._zotero_metadata = None
        self._cleaned_zotero_metadata = None
        self.documents_dir = None
    
    async def _get_total_results(self, search_term: str) -> int:
        """
        Get the total number of results for a search query.
        
        Args:
            search_term: The search query string
            
        Returns:
            int: Total number of results, or 0 if no results found
        """
        # Return cached result if available for the same search term
        if self._total_results is not None and self.search_term == search_term:
            return self._total_results
            
        params = {
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '1',  # Only need first result to get total count
            'q': search_term,
            'oq': '',
            'start': '1000'  # most accurate number is on the last page
        }
        client = httpx.AsyncClient(
            headers={**self.HEADERS, **{'Connection': 'close'}},
            proxy=self.proxies['http'] if self.proxies else None,
            follow_redirects=True
        )
        try:
            resp = await client.get(self.URL, params=params)
            if resp.is_success:
                soup = BeautifulSoup(resp.text, features="lxml")
                num_results_div = soup.find("div", id='gs_ab_md')

                if "there has been an internal server error" in soup.text:
                    logger.warning(f"Google Scholar internal server error encountered for search term '{search_term}'. Retrying with start=0...")
                    params['start'] = '0'
                    resp = await client.get(self.URL, params=params)
                    if resp.is_success:
                        soup = BeautifulSoup(resp.text, features="lxml")
                        num_results_div = soup.find("div", id='gs_ab_md')
                
                if num_results_div:
                    num_results_string = num_results_div.find("div", class_='gs_ab_mdw').text
                    if match := self.NUM_RESULTS_PAT.search(num_results_string):
                        num_results = int(match.group(1).replace(',', '').replace('.', ''))
                        # Cache the result
                        self._total_results = num_results
                        return num_results
                    else:
                        logger.error(f"Failed to extract number of results from '{num_results_string}' for search term '{search_term}' at URL: {resp.url}")
                else:
                    logger.error(f"Could not find results count div (gs_ab_md) in response for search term '{search_term}' at URL: {resp.url}")
        except Exception as e:
            logger.error(f"Error getting total results for '{search_term}': {e}")
                    
        return 0
    
    def _parse_result_page(self, page_soup: BeautifulSoup) -> list[dict]:
        parsed_data = []
        page_number = getattr(page_soup, 'page_number', -1)
        for result in page_soup.find_all("div", class_="gs_r gs_or gs_scl"):
            entry = self.parse_single_entry(result)
            entry['page_number'] = page_number
            entry['source_url']  = getattr(page_soup, 'source_url', None)
            parsed_data.append(entry)
        return parsed_data

    def parse_single_entry(self, result: BeautifulSoup) -> dict:
        entry = {}
        entry['id'] = result['data-cid']
        title_tag = result.find("h3", class_="gs_rt")
        if title_tag:
            if not title_tag.a:
                entry["title"] = title_tag.text.replace("[CITATION][C]",'')  # for non-hyperlinked results
                match = self.ARTICLE_CITATION_ID_PAT.search(str(result))
                if match:
                    entry['article_citation_id'] = match.group(1)
                else:
                    entry['article_citation_id'] = np.nan
            else:
                entry["title"] = title_tag.a.text
                entry["link"] = unquote(title_tag.a["href"])
                entry['article_citation_id'] = self.ARTICLE_CITATION_ID_DATA_CLK_PAT.search(title_tag.a['data-clk']).group(1)

        author_source_tag = result.find("div", class_="gs_a")
        if author_source_tag:
            entry["authors_source"] = author_source_tag.text
            if author_url := author_source_tag.find("a", href=True):
                entry['author_citation_id'] = self.AUTHOR_CITATION_ID_PAT.search(
                    author_url['href']).group(1)
            else:
                entry['author_citation_id'] = np.nan

        description_tag = result.find("div", class_="gs_rs")
        if description_tag:
            entry["description"] = description_tag.text

        cited_by_tag = result.find("a", href=lambda x: x and "cites=" in x)
        if cited_by_tag:
            entry["cited_by"] = cited_by_tag.text

        other_links = result.find_all("a", href=True)
        entry["other_links"] = {
            link.text: link["href"] 
            for link in other_links 
            if link.text not in ("Save", "Cite")
        }
        return entry
    

    def _parse_scholar_url(self, url: str) -> tuple:
        """
        Parse a Google Scholar URL and extract key parameters.
        
        Args:
            url: The complete Google Scholar URL
            
        Returns:
            tuple: (request_type, identifier, params)
        """
        parsed_url = urlparse(url)
        params = parse_qs(parsed_url.query)
        
        # Determine the type of URL and extract identifier
        if 'cluster' in params:
            request_type = 'cluster'
            identifier = params.get('cluster', [''])[0]
        elif 'q' in params:
            request_type = 'search'
            identifier = params.get('q', [''])[0]
        else:
            raise ValueError("URL must contain either 'cluster' or 'q' parameter")
        
        if not identifier:
            raise ValueError(f"No {request_type} identifier found in the provided URL")
            
        return request_type, identifier, params
    
    def _calculate_optimal_num(self, num_param_int: int, start_index: int, total_results: int) -> int:
        if num_param_int < 20:
            return num_param_int
        page_num = 21
        remaining = total_results - start_index
        if remaining < 20 and remaining > 0:
            page_num = remaining
        return page_num
    
    async def _generate_pagination_params(self, request_type: str, identifier: str, 
                                   base_params: dict, num_param_int: int) -> list[dict]:
        params_list = []
        
        # Get total results count for search queries
        actual_result_count = num_param_int
        if request_type == 'search':
            total_results = await self._get_total_results(identifier)
            if total_results <= 0:
                return []
            actual_result_count = min(total_results, 1000)  # Google Scholar caps at 1000
            num_pages = (actual_result_count + 19) // 20  # Ceiling division
            logger.info(f"Found {total_results} results for search term '{identifier}'")
        else:
            # For cluster URLs, use the specified num_param for pagination
            num_pages = (actual_result_count + 19) // 20  # Ceiling division
            logger.info(f"Using num={num_param_int} from URL for cluster ID '{identifier}', resulting in {num_pages} page(s)")
        
        # Generate parameters for each page
        for x in range(0, num_pages * 20, 20):
            # Calculate optimal num value to avoid captchas
            page_num = self._calculate_optimal_num(num_param_int, x, actual_result_count)
            
            # Create page parameters
            page_params = {
                'hl': base_params.get('hl', ['en'])[0],
                'as_sdt': base_params.get('as_sdt', ['0,5'])[0],
                'num': str(page_num),
                'start': str(x)
            }
            
            # Add type-specific parameters
            if request_type == 'search':
                page_params['q'] = identifier
                page_params['oq'] = base_params.get('oq', [''])[0]
            else:  # cluster
                page_params['cluster'] = identifier
            
            # Add any other parameters from the original URL
            for key, value_list in base_params.items():
                if key not in ['hl', 'as_sdt', 'num', 'start', 'q', 'oq', 'cluster']:
                    page_params[key] = value_list[0]
            
            params_list.append(page_params)
            
        return params_list
    

    async def _execute_requests_multi(self, all_params_list: list[dict], params_to_url: dict[int, str]) -> list:
        """
        Execute multiple requests concurrently with retry logic.
        
        Uses HTTPX AsyncClient to make parallel requests with proxy rotation.
        Implements a semaphore to limit concurrency and avoid overwhelming
        the target server. Failed requests (including CAPTCHAs) are retried
        with lower concurrency.
        
        Args:
            all_params_list: List of parameter dictionaries for each request
            params_to_url: Dictionary mapping parameter indices to original URLs
            
        Returns:
            list: List of response objects
        """
        _search_results = []
        failed_params = []
        
        # Common headers and client settings
        headers = dict(self.HEADERS)
        headers['Connection'] = 'close'  # Ensure proxy rotation
        
        # Create a client with limits and timeouts
        limits = httpx.Limits(max_connections=10, max_keepalive_connections=0)
        timeout = httpx.Timeout(30.0)
        
        # Helper function to process requests with a client
        async def process_requests(params_list, client, concurrency=10, is_retry=False, retry_attempt=0):
            results = []
            failures = []
            
            # Create a semaphore to limit concurrent requests
            semaphore = asyncio.Semaphore(concurrency)
            
            # Define the async request function
            async def fetch_url(params, idx):
                async with semaphore:
                    try:
                        request = client.build_request("GET", self.URL, params=params)
                        resp = await client.send(request)
                        
                        # Check if result needs to be retried: not OK or contains CAPTCHA
                        if not resp.is_success or 'div id="gs_captcha_c">' in resp.text:
                            return {"success": False, "params": params, "idx": idx}
                        else:
                            # Add metadata to response object
                            resp.page_number = idx
                            resp.source_url = params_to_url.get(idx)
                            return {"success": True, "response": resp}
                    except Exception as e:
                        logger.error(f"Error fetching URL: {e}")
                        return {"success": False, "params": params, "idx": idx}
            
            # Create progress bar
            desc = f"Retry attempt {retry_attempt}/{self.max_retries}" if is_retry else "Fetching results from multiple URLs"
            progress_bar = tqdm(total=len(params_list), desc=desc, colour="green")
            
            # Create tasks for all requests
            tasks = []
            for _, (params, param_idx) in enumerate(params_list):
                tasks.append(fetch_url(params, param_idx))
            
            # Process results as they complete
            for future in asyncio.as_completed(tasks):
                result = await future
                if result["success"]:
                    results.append(result["response"])
                else:
                    failures.append((result["params"], result["idx"]))
                progress_bar.update(1)
            
            progress_bar.close()
            return results, failures
        
        # First attempt - fetch all pages concurrently
        async with httpx.AsyncClient(
            headers=headers,
            proxy=self.proxies['http'] if self.proxies else None,
            limits=limits,
            timeout=timeout,
            follow_redirects=True
        ) as client:
            # Prepare initial params list with indices
            initial_params = [(params, idx) for idx, params in enumerate(all_params_list)]
            
            # Process initial requests
            initial_results, failed_params = await process_requests(initial_params, client)
            _search_results.extend(initial_results)
        
        # Retry failed requests up to max_retries times
        retry_count = 0
        while failed_params and retry_count < self.max_retries:
            retry_count += 1
            logger.info(f"Retry attempt {retry_count}/{self.max_retries}: Retrying {len(failed_params)} failed requests...")
            
            # Create a new async client with lower concurrency for retries
            async with httpx.AsyncClient(
                headers=headers,
                proxy=self.proxies['http'] if self.proxies else None,
                limits=httpx.Limits(max_connections=3, max_keepalive_connections=0),
                timeout=timeout,
                follow_redirects=True
            ) as retry_client:
                # Process retry requests
                retry_results, still_failed_params = await process_requests(
                    failed_params, 
                    retry_client, 
                    concurrency=3, 
                    is_retry=True,
                    retry_attempt=retry_count
                )
                
                _search_results.extend(retry_results)
                successful_retries = len(retry_results)
                
                # Update failed_params for next iteration
                failed_params = still_failed_params
                
                if successful_retries > 0:
                    logger.info(f"Retry attempt {retry_count}/{self.max_retries}: Successfully retried {successful_retries} out of {len(failed_params) + successful_retries} failed requests")
        
        # Final log message after all retries
        if not failed_params:
            logger.info(f"All requests were successfully completed after {retry_count} retry attempts")
        else:
            logger.warning(f"Some requests could not be completed. {len(failed_params)} requests failed after {self.max_retries} retry attempts")
        
        return _search_results

    async def _get_results(self, params_list: list[dict], request_type: str, identifier: str) -> list[BeautifulSoup]:
        """
        Get results from Google Scholar for a given set of parameters.
        
        Args:
            params_list: List of parameter dictionaries for each request
            request_type: Type of request ('search' or 'cluster')
            identifier: The search term or cluster ID
            
        Returns:
            List[BeautifulSoup]: List of BeautifulSoup objects containing parsed results
        """
        self.request_type = request_type
        
        if request_type == 'search':
            self.search_term = identifier
            self.search_term_filter.search_term = identifier
        else:  # cluster
            self.cluster_id = identifier
            self.search_term_filter.search_term = f"cluster:{identifier}"
        
        # Create mappings for multi-URL execution
        dummy_url = "dummy_url"  # Just a placeholder
        params_to_url = {i: dummy_url for i in range(len(params_list))}
        
        # Execute the requests using the multi-URL method
        _search_results = await self._execute_requests_multi(
            params_list,
            params_to_url
        )
                    
        # Parse the response content
        soups = []
        for page_response in _search_results:
            soup = BeautifulSoup(page_response.text, parse_only=self.STRAINER, features="lxml")
            soup.page_number = page_response.page_number  # Transfer page number from response to soup
            soups.append(soup)

        self._search_results = soups
        return soups
        
    async def get_results_from_url(self, url: str) -> list[BeautifulSoup]:
        """
        Get results from a Google Scholar URL (either search or cluster).
        
        Args:
            url: The complete Google Scholar URL
            
        Returns:
            List[BeautifulSoup]: List of BeautifulSoup objects containing parsed results
        """
        # Parse the URL to extract parameters
        request_type, identifier, params = self._parse_scholar_url(url)
        
        # Extract other parameters with defaults
        num_param = params.get('num', ['100'])[0]
        num_param_int = int(num_param) if num_param.isdigit() else 100
        
        # Generate parameters for all pages
        params_list = await self._generate_pagination_params(request_type, identifier, params, num_param_int)
        if not params_list:
            logger.info(f"No results found for {request_type} '{identifier}'")
            return []
        
        # Log the request
        desc = f"search term '{identifier}'" if request_type == 'search' else f"cluster ID '{identifier}'"
        logger.info(f"Fetching results for {desc}")
        
        return await self._get_results(params_list, request_type, identifier)
    
    async def get_search_results(self, search_term: str) -> list[BeautifulSoup]:
        """
        Get search results from Google Scholar for a given search term.
        
        Args:
            search_term: The search query string
            
        Returns:
            List[BeautifulSoup]: List of BeautifulSoup objects containing parsed search results
        """
        # Build the search URL
        search_url = f"{self.URL}?q={search_term}&hl=en&as_sdt=0,5&num=21"
        return await self.get_results_from_url(search_url)
        
    async def get_cluster_results(self, cluster_id: str, max_results: int = 100, **kwargs) -> list[BeautifulSoup]:
        """
        Get results from a Google Scholar cluster URL.
        
        Args:
            cluster_id: The cluster ID from the URL
            max_results: Maximum number of results to fetch (default: 100)
            **kwargs: Additional parameters to include in the request
            
        Returns:
            List[BeautifulSoup]: List of BeautifulSoup objects containing parsed cluster results
        """
        # Adjust max_results if it's 20 to avoid captcha
        num_param = max_results
        if num_param == 20:
            num_param = 21
            
        # Build the cluster URL
        cluster_url = f"{self.URL}?cluster={cluster_id}&hl=en&as_sdt=0,5&num={num_param}"
        
        # Add any additional parameters
        for key, value in kwargs.items():
            cluster_url += f"&{key}={value}"
            
        return await self.get_results_from_url(cluster_url)
        

    async def get_results_from_multiple_urls(self, urls: list[str]) -> dict[str, list[BeautifulSoup]]:
        """
        Get results from multiple Google Scholar URLs concurrently.
        
        Args:
            urls: List of complete Google Scholar URLs (either search or cluster)
            
        Returns:
            Dict[str, List[BeautifulSoup]]: Dictionary mapping each URL to its list of BeautifulSoup results
        """
        if not urls:
            return {}
            
        # Generate parameter sets for each URL and track which indices belong to which URL
        all_params_list = []
        params_to_url = {}  # Map params index to original URL
        for url in urls:
            try:
                request_type, identifier, params = self._parse_scholar_url(url)
                num_param = params.get('num', ['100'])[0]
                num_param_int = int(num_param) if num_param.isdigit() else 100
                
                params_list = self._generate_pagination_params(request_type, identifier, params, num_param_int)
                if not params_list:
                    logger.info(f"No results found for {request_type} '{identifier}' at URL: {url}")
                    continue
                    
                for param in params_list:
                    params_to_url[len(all_params_list)] = url
                    all_params_list.append(param)
                    
            except Exception as e:
                logger.error(f"Error processing URL {url}: {e}")
        
        if not all_params_list:
            logger.warning("No valid URLs to process")
            return {}
        
        # Execute all requests concurrently
        _search_results = await self._execute_requests_multi(
            all_params_list, 
            params_to_url
        )
        # Build a flat list of soups, each tagged with its source_url
        soups: list[BeautifulSoup] = []
        for page_response in _search_results:
            soup = BeautifulSoup(page_response.text, parse_only=self.STRAINER, features="lxml")
            soup.page_number = page_response.page_number
            soup.source_url = page_response.source_url
            soups.append(soup)
        
        return soups
    
    
    def parse_results(self, results=None) -> pd.DataFrame:
        """
        Parse results into a pandas DataFrame.
        
        Args:
            results: Optional list of BeautifulSoup objects to parse. If None, uses self._search_results.
            
        Returns:
            pd.DataFrame: DataFrame containing parsed results
        """
        # Use provided results or fall back to instance variable
        results_to_parse = results if results is not None else self._search_results
        
        if not results_to_parse:
            logger.error("No results to parse. Call get_search_results() or get_cluster_results() first.")
            return pd.DataFrame()

        entries = []
        for page_soup in results_to_parse:
            for entry in self._parse_result_page(page_soup):
                entries.append(entry)
        df = pd.DataFrame(entries)
        # Handle duplicate entries, using ID as a unique identifier
        mask = df['id'].isna()
        df = pd.concat([df[mask], df[~mask].drop_duplicates(subset=['id', 'title'])]).reset_index(drop=True)
        
        # Generate a unique ID for each entry
        df['unique_id'] = ['id_' + str(i) for i in range(1, len(df) + 1)]
        
        # Clean and extract additional fields
        if 'link' in df.columns:
            df["link"] = df["link"].str.replace(r'([&?])pq-origsite=gscholar&?', r'\1', regex=True).str.rstrip('?&')
            df['doi'] = df['link'].apply(extract_doi)
            df['doi'] = df['doi'].apply(lambda x: f"https://doi.org/{x}" if pd.notna(x) else None)
            df['url'] = df['link'].fillna(df['doi'])
            df["domain"] = df["link"].apply(extract_domain)
            df = df[df['link'].notna()]

        if 'cited_by' in df.columns:
            df['cited_by'] = df['cited_by'].str.replace("Cited by ",'', regex=False).astype(float)
        
        # Extract PDF and cached URLs from other_links
        df['pdf_url'] = df['other_links'].apply(self._extract_link_from_other_links, link_type='pdf')
        df['cached_url'] = df['other_links'].apply(self._extract_link_from_other_links, link_type='cached')
        df['alternative_url'] = df['other_links'].apply(self._extract_link_from_other_links, link_type='alternative')
        
        # Format titles with titlecase
        df['title'] = df['title'].apply(lambda x: titlecase(x) if pd.notna(x) else x)
        
        # Format cached URL
        df.loc[df['cached_url'].notna(), 'cached_url'] = 'https://scholar.googleusercontent.com/scholar?q=cache:' + df['id'].astype(str) + ':scholar.google.com'
        
        self._parsed_results = df
        
        # Create documents directory
        identifier = self.search_term if self.request_type == 'search' else f"cluster_{self.cluster_id}"
        self.documents_dir = PROJECT_DIR / "documents" / identifier.replace(" ", "_")
        self.documents_dir.mkdir(parents=True, exist_ok=True)
        
        if self.request_type == 'search':
            logger.info(f"Parsed {len(self._parsed_results)}/{min(1000, self._total_results or 0)} total results for search term '{self.search_term}'")
        else:
            logger.info(f"Parsed {len(self._parsed_results)} total results for cluster ID '{self.cluster_id}'")
        
        return df
        
    
    @staticmethod
    def _extract_link_from_other_links(d, link_type: str):
        """
        Extract a specific type of link from other_links dictionary.
        
        Args:
            d: Dictionary of other links
            link_type: Type of link to extract ('alternative', 'pdf', or 'cached')
            
        Returns:
            str or None: Extracted link if found, otherwise None
        """
        if not isinstance(d, dict):
            return None
            
        if link_type == 'alternative':
            for key, value in d.items():
                if isinstance(key, str) and (match := re.search(r'All (\d+) versions', key, re.IGNORECASE)):
                    num = int(match.group(1))
                    new_num = num if num != 20 else 21
                    return f"https://scholar.google.com{re.sub(r'num=\d+', f'num={new_num}', value)}"
        
        elif link_type == 'pdf':
            for key, value in d.items():
                if (isinstance(key, str) and re.search(r'\[PDF\]', key, re.IGNORECASE)) or \
                (isinstance(value, str) and 'viewcontent' in value.lower()):
                    return value
        
        elif link_type == 'cached':
            return d.get("Cached") or d.get("View as HTML")
            
        return None
        
    async def fetch_and_parse_search(self, search_term: str) -> pd.DataFrame:
        """
        Fetch and parse search results in a single operation.
        
        This is a convenience method that combines fetching and parsing
        into a single call. It uses async HTTPX with proxy rotation to
        fetch results in parallel, then parses them into a DataFrame.
        
        Args:
            search_term: The search query string
            
        Returns:
            pd.DataFrame: DataFrame containing parsed search results
        """
        results = await self.get_search_results(search_term)
        df = self.parse_results(results)
        csv_path = self.documents_dir / f"{search_term.replace(' ', '_')}_{int(time.time())}.csv"
        df.to_csv(csv_path, index=False)
        print(f"Saved search results to {csv_path.relative_to(PROJECT_DIR)}")
        return df
    
    async def fetch_and_parse_url(self, url: str) -> pd.DataFrame:
        """
        Fetch and parse results from a Google Scholar URL in a single operation.
        
        This is a convenience method that combines fetching and parsing
        into a single call. It handles both search and cluster URLs.
        
        Args:
            url: The complete Google Scholar URL (either search or cluster)
            
        Returns:
            pd.DataFrame: DataFrame containing parsed results
        """
        results = await self.get_results_from_url(url)
        return self.parse_results(results)
    
    async def fetch_and_parse_cluster(self, cluster_id: str, max_results: int = 100, **kwargs) -> pd.DataFrame:
        """
        Fetch and parse cluster results in a single operation.
        
        This is a convenience method that combines fetching and parsing
        into a single call. It's specifically for cluster URLs, which
        show all papers citing a particular paper.
        
        Args:
            cluster_id: The cluster ID from the URL
            max_results: Maximum number of results to fetch (default: 100)
            **kwargs: Additional parameters to include in the request
            
        Returns:
            pd.DataFrame: DataFrame containing parsed cluster results
        """
        results = await self.get_cluster_results(cluster_id, max_results, **kwargs)
        return self.parse_results(results)
