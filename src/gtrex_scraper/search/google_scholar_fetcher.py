"""
google_scholar_fetcher.py

A specialized fetcher for Google Scholar search results.
This handles the specific logic for searching Google Scholar
and parsing the search results.
"""

import logging
import os
import re
from concurrent.futures import as_completed
from typing import Dict, List, Optional, Union
from urllib.parse import unquote

import numpy as np
import pandas as pd
import requests
import openai
from bs4 import BeautifulSoup, SoupStrainer
from curl_cffi import requests as curl_requests
from dotenv import load_dotenv
from requests_futures.sessions import FuturesSession
from requests_ip_rotator import EXTRA_REGIONS, ApiGateway
from titlecase import titlecase
from tqdm import tqdm

from ..utils.logging_setup import SearchTermFilter, configure_third_party_loggers, setup_logger
from ..utils.utils import PROJECT_DIR, extract_domain, extract_doi

# Configure logging
configure_third_party_loggers()
logger = setup_logger(name=__name__)

class GoogleScholarFetcher:
    """
    A specialized fetcher for Google Scholar search results.
    Handles the search logic, results parsing, and metadata extraction.
    """
    
    article_citation_id_pat = re.compile(r"&d=(\d+)")
    author_citation_id_pat = re.compile(r"/citations\?user=(.*?)&")
    num_results_pat = re.compile(r"(\d{1,3}(?:[.,]\d{3})*) results")
    url = 'https://scholar.google.com/scholar'
    headers = {
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
    }
    strainer = SoupStrainer("div", id='gs_res_ccl')
    
    def __init__(self, use_gateway: bool = True, use_openai: bool = False, 
                 log_level=logging.DEBUG, log_file=PROJECT_DIR/"scraper.log"):
        """
        Initialize the Google Scholar fetcher.
        
        Args:
            use_gateway: Whether to use API Gateway for IP rotation
            use_openai: Whether to use OpenAI for parsing (experimental)
            log_level: Logging level
            log_file: Path to log file
        """
        # Set up custom logger if needed
        if log_level != logging.DEBUG or log_file != PROJECT_DIR/"scraper.log":
            global logger
            logger = setup_logger(name=__name__, log_level=log_level, log_file=log_file)
        
        # Set up search term filter for logger
        self.search_term_filter = SearchTermFilter(search_term='N/A')
        logger.addFilter(self.search_term_filter)
        
        # Initialize IP rotation if requested
        self.gateway = None
        if use_gateway:
            load_dotenv()
            if not os.getenv('AWS_ACCESS_KEY_ID'):
                raise EnvironmentError("AWS_ACCESS_KEY_ID environment variable is required but not set")
            if not os.getenv('AWS_SECRET_ACCESS_KEY'):
                raise EnvironmentError("AWS_SECRET_ACCESS_KEY environment variable is required but not set")
            self.gateway = ApiGateway("https://scholar.google.com", regions=EXTRA_REGIONS, verbose=False)
            self.gateway.start()
        
        # Initialize OpenAI parser if requested
        self.use_openai = use_openai
        self.openai_parser = None
        self.client = None
        
        if use_openai:
            if not os.getenv('OPENAI_API_KEY'):
                raise EnvironmentError("OPENAI_API_KEY environment variable is required but not set when use_openai=True")
            self.client = openai.AsyncClient()
        
        # Set defaults
        self.search_term = None
        self._search_results = None
        self._parsed_results = None
        self._zotero_metadata = None
        self._cleaned_zotero_metadata = None
        self.documents_dir = None
    
    def _get_total_results(self, search_term: str) -> int:
        """
        Get the total number of results for a search query.
        
        Args:
            search_term: The search query string
            
        Returns:
            int: Total number of results, or 0 if no results found
        """
        params = {
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '1',  # Only need first result to get total count
            'q': search_term,
            'oq': '',
            'start': '1000'  # most accurate number is on the last page
        }
        
        with requests.Session() as session:
            # Get NID cookie for authentication
            initial_response = requests.get("https://scholar.google.com")
            if "NID" in initial_response.cookies:
                session.cookies.update({"NID": initial_response.cookies["NID"]})
                
            # Fetch search results
            resp = session.get(self.url, headers=self.headers, params=params)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, features="lxml")
                num_results_div = soup.find("div", id='gs_ab_md')
                
                # If server error, retry with first page
                if "there has been an internal server error" in soup.text:
                    logger.warning(f"Google Scholar internal server error encountered for search term '{search_term}'. Retrying with start=0...")
                    params['start'] = '0'
                    resp = session.get(self.url, headers=self.headers, params=params)
                    if resp.status_code == 200:
                        soup = BeautifulSoup(resp.text, features="lxml")
                        num_results_div = soup.find("div", id='gs_ab_md')
                
                # Extract total results count
                if num_results_div:
                    num_results_string = num_results_div.find("div", class_='gs_ab_mdw').text
                    if match := self.num_results_pat.search(num_results_string):
                        num_results = int(match.group(1).replace(',', '').replace('.', ''))
                        return num_results
                    else:
                        logger.error(f"Failed to extract number of results from '{num_results_string}' for search term '{search_term}' at URL: {resp.url}")
                else:
                    logger.error(f"Could not find results count div (gs_ab_md) in response for search term '{search_term}' at URL: {resp.url}")
                    
        return 0
    
    def _parse_result_page(self, page_soup: BeautifulSoup) -> List[Dict]:
        """
        Parse a single page of Google Scholar results.
        
        Args:
            page_soup: BeautifulSoup object containing the page content
            
        Returns:
            List[Dict]: List of dictionaries containing parsed results
        """
        parsed_data = []
        page_number = getattr(page_soup, 'page_number', -1)

        for result in page_soup.find_all("div", class_="gs_r gs_or gs_scl"):
            entry = {'page_number': page_number}
            
            # Extract title and URL
            title_tag = result.find("h3", class_="gs_rt")
            if title_tag:
                if not title_tag.a:
                    entry["title"] = title_tag.text.replace("[CITATION][C]",'')  # for non-hyperlinked results
                else:
                    entry["title"] = title_tag.a.text
                    entry["link"] = unquote(title_tag.a["href"])
                    entry['id'] = title_tag.a['id']
                    entry['article_citation_id'] = self.article_citation_id_pat.search(
                        title_tag.a['data-clk']).group(1)

            # Extract author and source info
            author_source_tag = result.find("div", class_="gs_a")
            if author_source_tag:
                entry["authors_source"] = author_source_tag.text
                if author_url := author_source_tag.find("a", href=True):
                    entry['author_citation_id'] = self.author_citation_id_pat.search(
                        author_url['href']).group(1)
                else:
                    entry['author_citation_id'] = np.nan
                    
            # Extract description
            description_tag = result.find("div", class_="gs_rs")
            if description_tag:
                entry["description"] = description_tag.text

            # Extract citation count
            cited_by_tag = result.find("a", href=lambda x: x and "cites=" in x)
            if cited_by_tag:
                entry["cited_by"] = cited_by_tag.text

            # Extract other links
            other_links = result.find_all("a", href=True)
            entry["other_links"] = {
                link.text: link["href"] 
                for link in other_links 
                if link.text not in ("Save", "Cite")
            }

            parsed_data.append(entry)

        return parsed_data
    
    def get_search_results(self, search_term: str) -> List[BeautifulSoup]:
        """
        Get search results from Google Scholar for a given search term.
        
        Args:
            search_term: The search query string
            
        Returns:
            List[BeautifulSoup]: List of BeautifulSoup objects containing parsed search results
        """
        self.search_term = search_term
        self.search_term_filter.search_term = search_term
        
        # Get total number of results
        total_results = self._get_total_results(search_term)
        total_results = min(total_results, 1000)  # Google Scholar caps at 1000
        if total_results == 0:
            logger.info(f"No results found for search term '{search_term}'")
            return []
            
        logger.info(f"Found {total_results} results for search term '{search_term}'")
        num_pages = (total_results + 19) // 20  # Ceiling division to get number of pages
        
        # Create parameter list for each page
        params_list = [{
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '21',  # max results per page is 20, but setting it exactly at 20 triggers a captcha
            'q': search_term,
            'oq': '',
            'start': str(x)
        } for x in range(0, num_pages * 20, 20)]
        
        _search_results = []
        failed_params = []
        
        # First attempt - fetch all pages concurrently
        with FuturesSession(max_workers=5) as session:
            session.headers.update(self.headers)
            if self.gateway:
                session.mount('https://scholar.google.com/', self.gateway)
                
            futures = [session.get(self.url, params=params) for params in params_list]
            futures_to_index = {future: idx for idx, future in enumerate(futures)}
            
            progress_bar = tqdm(total=len(futures), desc="Fetching search results", colour="green")
            for future in as_completed(futures):
                try:
                    resp = future.result()
                    page_num = futures_to_index[future]
                    params = params_list[page_num]
                    if 400 <= resp.status_code < 500:  # Any 4xx status code
                        failed_params.append((params, page_num))
                    else:
                        resp.page_number = page_num  # Add page number to response object
                        _search_results.append(resp)
                except Exception:
                    page_num = futures_to_index[future]
                    failed_params.append((params_list[page_num], page_num))
                progress_bar.update(1)
            progress_bar.close()
        
        # Retry failed requests
        if failed_params:
            logger.info(f"Retrying {len(failed_params)} failed requests for search term '{search_term}'...")
            successful_retries = 0
            with FuturesSession(max_workers=5) as session:  # Lower concurrency for retries
                if self.gateway:
                    session.mount('https://scholar.google.com/', self.gateway)
                    
                retry_futures = [session.get(self.url, headers=self.headers, params=params) 
                               for params, _ in failed_params]
                retry_progress = tqdm(total=len(retry_futures), desc="Retrying failed requests", colour="green")
                
                for future, (_, page_num) in zip(as_completed(retry_futures), failed_params):
                    try:
                        resp = future.result()
                        if resp.status_code < 400 or resp.status_code >= 500:  # Accept anything but 4xx
                            resp.page_number = page_num  # Add page number to response object
                            _search_results.append(resp)
                            successful_retries += 1
                    except Exception:
                        continue
                    retry_progress.update(1)
                retry_progress.close()

            if successful_retries == len(failed_params):
                logger.info(f"All {successful_retries} failed requests were successfully retried for search term '{search_term}'")
            else:
                logger.warning(f"Some failed requests could not be retried. Successfully retried {successful_retries} out of {len(failed_params)} failed requests for search term '{search_term}'")
                    
        # Parse the response content
        soups = []
        for page_response in _search_results:
            soup = BeautifulSoup(page_response.text, parse_only=self.strainer, features="lxml")
            soup.page_number = page_response.page_number  # Transfer page number from response to soup
            soups.append(soup)

        self._search_results = soups
        return soups
    
    def parse_search_results(self) -> pd.DataFrame:
        """
        Parse search results into a pandas DataFrame.
            
        Returns:
            pd.DataFrame: DataFrame containing parsed search results
        """
        if not self._search_results:
            logger.error("No search results to parse. Call get_search_results() first.")
            return pd.DataFrame()
            
        # Parse each page and combine results
        dfs = [pd.DataFrame(self._parse_result_page(page_response)) 
               for page_response in self._search_results]
               
        # Combine into a single DataFrame
        df = pd.concat(dfs, ignore_index=True)
        
        # Handle duplicate entries, using ID as a unique identifier
        mask = df['id'].isna()
        df = pd.concat([df[mask], df[~mask].drop_duplicates(subset=['id', 'link'])]).reset_index(drop=True)
        
        # Generate a unique ID for each entry
        df['unique_id'] = ['id_' + str(i) for i in range(1, len(df) + 1)]
        
        # Clean and extract additional fields
        df["link"] = df["link"].str.replace(r'([&?])pq-origsite=gscholar&?', r'\1', regex=True).str.rstrip('?&')
        df['doi'] = df['link'].apply(extract_doi)
        df['cited_by'] = df['cited_by'].str.replace("Cited by ",'').astype(float)
        df["domain"] = df["link"].apply(extract_domain)
        df['doi'] = df['doi'].apply(lambda x: f"https://doi.org/{x}" if pd.notna(x) else None)
        df['url'] = df['link'].fillna(df['doi'])
        
        # Extract PDF and cached URLs from other_links
        df['pdf_url'] = df['other_links'].apply(self._extract_pdf_link)
        df['cached_url'] = df['other_links'].apply(self._extract_cached_link)
        
        # Format titles with titlecase
        df['title'] = df['title'].apply(lambda x: titlecase(x) if pd.notna(x) else x)
        
        # Format cached URL
        df.loc[df['cached_url'].notna(), 'cached_url'] = 'https://scholar.googleusercontent.com/scholar?q=cache:' + df['id'].astype(str) + ':scholar.google.com'
        
        self._parsed_results = df
        
        # Create documents directory
        self.documents_dir = PROJECT_DIR / "documents" / self.search_term.replace(" ", "_")
        self.documents_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Parsed {len(self._parsed_results)}/{min(1000,self._get_total_results(self.search_term))} total results for search term '{self.search_term}'")
        
        return df
    
    @staticmethod
    def _extract_pdf_link(d):
        """
        Extract PDF link from other_links dictionary.
        
        Args:
            d: Dictionary of other links
            
        Returns:
            str or None: PDF link if found, otherwise None
        """
        if isinstance(d, dict):
            for key, value in d.items():
                if (isinstance(key, str) and re.search(r'\[PDF\]', key, re.IGNORECASE)) or \
                (isinstance(value, str) and 'viewcontent' in value.lower()):
                    return value
        return None

    @staticmethod
    def _extract_cached_link(d):
        """
        Extract cached link from other_links dictionary.
        
        Args:
            d: Dictionary of other links
            
        Returns:
            str or None: Cached link if found, otherwise None
        """
        if isinstance(d, dict):
            return d.get("Cached") or d.get("View as HTML")
        return None
        
    async def parse_with_openai(self, results: Union[BeautifulSoup, List[BeautifulSoup]], model: str = "gpt-4") -> List[Dict]:
        """
        Parse Google Scholar results using OpenAI's structured output capabilities.
        This is an experimental feature that must be enabled with use_openai=True when initializing the fetcher.
        
        Args:
            results: BeautifulSoup object or list of BeautifulSoup objects containing search results
            model: OpenAI model to use for parsing
            
        Returns:
            List[Dict]: List of dictionaries containing parsed results
        """
        if not self.use_openai:
            raise RuntimeError("OpenAI parsing is disabled. Initialize with use_openai=True to enable this feature.")
        
        # Lazy-load the OpenAI parser module only when needed
        if self.openai_parser is None:
            try:
                from .openai_parser import OpenAIParser
                self.openai_parser = OpenAIParser(self.client, self.author_citation_id_pat)
            except ImportError:
                raise ImportError("Could not import OpenAI parser module. Make sure it exists in the package.")
        
        # Handle both single BeautifulSoup object and list of objects
        if isinstance(results, list):
            all_results = []
            for soup in results:
                parsed = await self.openai_parser.parse_results(soup, model)
                all_results.extend(parsed)
            return all_results
        else:
            return await self.openai_parser.parse_results(results, model)
    
    def __del__(self):
        """Clean up resources."""
        if hasattr(self, 'gateway') and self.gateway:
            self.gateway.shutdown()
