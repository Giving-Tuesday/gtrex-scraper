import logging
import os
import re
from concurrent.futures import as_completed
from typing import Dict, List, Union
from urllib.parse import unquote, urlparse

import numpy as np
import openai
import pandas as pd
import requests
from bs4 import BeautifulSoup, SoupStrainer
from curl_cffi import requests as curl_requests
from dotenv import load_dotenv
from requests_futures.sessions import FuturesSession
from requests_ip_rotator import EXTRA_REGIONS, ApiGateway
from titlecase import titlecase
from tqdm import tqdm

from gtrex_scraper.logging_setup import (
    SearchTermFilter,
    configure_third_party_loggers,
    setup_logger,
)
from gtrex_scraper.utils import DOCUMENTS_DIR, PROJECT_DIR

configure_third_party_loggers()
logger = setup_logger(name=__name__)
logger.propagate = False

class GoogleScholarScraper:

    article_citation_id_pat = re.compile(r"&d=(\d+)")
    author_citation_id_pat = re.compile(r"/citations\?user=(.*?)&")
    doi_pat = re.compile(r"(10\.[^/]*(?:/[^/]*)?)")
    num_results_pat = re.compile(r"(\d{1,3}(?:[.,]\d{3})*) results")
    url = 'https://scholar.google.com/scholar'
    headers = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'}
    strainer = SoupStrainer("div", id='gs_res_ccl')
    
    @staticmethod
    def make_curl_request(url, headers=None):
        """Make a curl request to the specified URL with optional headers."""
        if headers:
            return curl_requests.get(url, headers=headers)
        return curl_requests.get(url)


    @staticmethod
    def extract_pdf_link(d):
        if isinstance(d, dict):
            for key, value in d.items():
                if (isinstance(key, str) and re.search(r'\[PDF\]', key, re.IGNORECASE)) or \
                (isinstance(value, str) and 'viewcontent' in value.lower()):
                    return value
        return None

    @staticmethod
    def extract_doi(text):
        if not isinstance(text, str):
            return None

        pattern = re.compile(
            r"""
            (10\.\d{4,}              # DOI prefix
            /
            (?![&\?@])              
            [^\s\?&@]*?             # greedy path (includes / if present)
            )
            (?=\.pdf|/pdf|/html|/full|[\?&@]|$)  # stop before these endings
            """, re.VERBOSE
        )

        match = pattern.search(text)
        if not match:
            return None

        doi = match.group(1)

        if "/978" in doi:
            base, rest = doi.split("/978", 1)
            rest = "978" + rest
            rest = rest.split("/", 1)[0]  # stop at first slash after ISBN
            return f"{base}/{rest}"

        return doi

    def __init__(self, use_gateway: bool = True, use_openai: bool = False, log_level=logging.DEBUG, log_file=PROJECT_DIR/"scraper.log"):
        if log_level != logging.DEBUG or log_file != PROJECT_DIR/"scraper.log":
            global logger
            logger = setup_logger(name=__name__, log_level=log_level, log_file=log_file)
        
        self.search_term_filter = SearchTermFilter(search_term='N/A')
        logger.addFilter(self.search_term_filter)
        
        load_dotenv()
        if use_gateway:
            if not os.getenv('AWS_ACCESS_KEY_ID'):
                raise EnvironmentError("AWS_ACCESS_KEY_ID environment variable is required but not set")
            if not os.getenv('AWS_SECRET_ACCESS_KEY'):
                raise EnvironmentError("AWS_SECRET_ACCESS_KEY environment variable is required but not set")
            self.gateway = ApiGateway("https://scholar.google.com", regions=EXTRA_REGIONS, verbose=False)
            self.gateway.start()
        
        if use_openai and not os.getenv('OPENAI_API_KEY'):
            raise EnvironmentError("OPENAI_API_KEY environment variable is required but not set when use_openai=True")
        
        self.use_openai = use_openai
        self.openai_parser = None
        
        if use_openai:
            self.client = openai.AsyncClient()

    def _get_total_results(self, search_term: str) -> int:
        """
        Get the total number of results for a search query.
        
        Args:
            search_term: The search query string
            
        Returns:
            Total number of results, or 0 if no results found
        """
        params = {
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '1',  # Only need first result to get total count
            'q': search_term,
            'oq': '',
            'start': '1000' # most accurate number is on the last page of results and onwards
        }
        
        with requests.Session() as session:
            initial_response = requests.get("https://scholar.google.com")
            if "NID" in initial_response.cookies:
                session.cookies.update({ "NID": initial_response.cookies["NID"]})
            resp = session.get(self.url, headers=self.headers, params=params)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, features="lxml")
                num_results_div = soup.find("div", id='gs_ab_md')
                if "there has been an internal server error" in soup.text: # retry with the first page of results if you get an internal server error
                    logger.warning(f"Google Scholar internal server error encountered for search term '{search_term}'. Retrying with start=0...")
                    params['start'] = '0'
                    resp = session.get(self.url, headers=self.headers, params=params)
                    if resp.status_code == 200:
                        soup = BeautifulSoup(resp.text, features="lxml")
                        num_results_div = soup.find("div", id='gs_ab_md')
                if num_results_div:
                    num_results_string = num_results_div.find("div", class_='gs_ab_mdw').text
                    if match := self.num_results_pat.search(num_results_string):
                        num_results = int(match.group(1).replace(',', '').replace('.', ''))
                        return num_results
                    else:
                        logger.error(f"Failed to extract number of results from '{num_results_string}' for search term '{search_term}' at URL: {resp.url}")
                else:
                    logger.error(f"Could not find results count div (gs_ab_md) in response for search term '{search_term}' at URL: {resp.url}")


    def _parse_result_page(self, page_soup: BeautifulSoup) -> List[Dict]:
        """Parse a single page of Google Scholar results."""
        parsed_data = []
        page_number = getattr(page_soup, 'page_number', -1)

        for result in page_soup.find_all("div", class_="gs_r gs_or gs_scl"):
            entry = {'page_number': page_number}
            title_tag = result.find("h3", class_="gs_rt")
            if title_tag:
                if not title_tag.a:
                    entry["title"] = title_tag.text.replace("[CITATION][C]",'') # for non-hyperlinked search results
                else:
                    entry["title"] = title_tag.a.text
                    entry["link"] = unquote(title_tag.a["href"])
                    entry['id'] = title_tag.a['id']
                    entry['article_citation_id'] = self.article_citation_id_pat.search(
                        title_tag.a['data-clk']).group(1)

            author_source_tag = result.find("div", class_="gs_a")
            if author_source_tag:
                entry["authors_source"] = author_source_tag.text
                if author_url := author_source_tag.find("a", href=True):
                    entry['author_citation_id'] = self.author_citation_id_pat.search(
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

            parsed_data.append(entry)

        return parsed_data

    def get_search_results(self, search_term: str) -> List[BeautifulSoup]:
        """
        Get search results from Google Scholar for a given search term.
        
        Args:
            search_term: The search query string
            
        Returns:
            List of BeautifulSoup objects containing the parsed search results
        """
        self.search_term = search_term
        self.search_term_filter.search_term = search_term
        total_results = self._get_total_results(search_term)
        total_results = min(total_results, 1000) # Google Scholar caps at 1000
        if total_results == 0:
            logger.info(f"No results found for search term '{search_term}'")
            return []
        logger.info(f"Found {total_results} results for search term '{search_term}'")
        num_pages = (total_results + 19) // 20  # Ceiling division to get number of pages
        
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
        
        # First attempt
        with FuturesSession(max_workers=5) as session:
            session.headers.update(self.headers)
            session.mount('https://scholar.google.com/', self.gateway)
            futures = [session.get(self.url, params=params) 
                      for params in params_list]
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
                    
        soups = []
        for page_response in _search_results:
            soup = BeautifulSoup(page_response.text, parse_only=self.strainer, features="lxml")
            soup.page_number = page_response.page_number  # Transfer page number from response to soup
            soups.append(soup)

        self._search_results = soups

    def parse_search_results(self) -> pd.DataFrame:
        """
        Parse search results into a pandas DataFrame.
            
        Returns:
            pandas DataFrame containing parsed search results
        """
        dfs = [pd.DataFrame(self._parse_result_page(page_response)) 
               for page_response in self._search_results]
        df = pd.concat(dfs, ignore_index=True)
        mask = df['id'].isna()
        df = pd.concat([df[mask], df[~mask].drop_duplicates(subset=['id', 'link'])]).reset_index(drop=True)
        df["link"] = df["link"].str.replace(r'([&?])pq-origsite=gscholar&?', r'\1', regex=True).str.rstrip('?&') # search.proquest.com.
        df['doi'] = df['link'].apply(self.extract_doi)
        df['cited_by'] = df['cited_by'].str.replace("Cited by ",'').astype(float)
        df["domain"] = df["link"].apply(lambda x: urlparse(x).netloc.replace("www.", "") if pd.notna(x) else x)
        df['doi'] = df['doi'].apply(lambda x: f"https://doi.org/{x}" if pd.notna(x) else None)
        df['url'] = df['doi'].fillna(df['link'])
        df['pdf_url'] = df['other_links'].apply(self.extract_pdf_link)
        df['title'] = df['title'].apply(lambda x: titlecase(x) if pd.notna(x) else x)
        df['cached_version'] = df['other_links'].str['View as HTML']
        df['unique_id'] = ['id_' + str(i) for i in range(1, len(df) + 1)]
        df.loc[df['cached_version'].notna(), 'cached_version'] = 'https://scholar.googleusercontent.com/scholar?q=cache:' + df['id'].astype(str) + ':scholar.google.com' # default cached version url includes the aforementioned "num=20" parameter which triggers a captcha
        self._parsed_results = df

        self.documents_dir = DOCUMENTS_DIR / self.search_term.replace(" ", "_")
        self.documents_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Parsed {len(self._parsed_results)}/{min(1000,self._get_total_results(self.search_term))} total results for search term '{self.search_term}'")

    def get_zotero_metadata(self) -> pd.DataFrame:
        """
        Get metadata from Zotero translation server for DOIs in the DataFrame.
        
        Returns:
            DataFrame containing Zotero metadata for the DOIs
        """
        # Check if Zotero translation server is running
        try:
            requests.get('http://127.0.0.1:1969')
        except ConnectionRefusedError:
            raise ConnectionError("Zotero translation server is not running. Start it with 'npm start' in the translation-server directory")
        
        zotero_results = []
        # results_with_doi = self._parsed_results.dropna(subset=['doi']).reset_index(drop=True)
        # Keep the original index to link back to _parsed_results
        results_with_url = self._parsed_results.dropna(subset=['url']).reset_index()
        futures = {}
        with FuturesSession(max_workers=10) as session:
            for i, row in results_with_url.iterrows():
                future = session.post(
                    'http://127.0.0.1:1969/web',
                    headers={'Content-Type': 'text/plain'},
                    data=row['url'].encode('utf-8'),
                )
                futures[future] = i
            
            for future in as_completed(futures):
                i = futures[future]
                if i % 100 == 0:
                    logger.info(f"Processing item {i}/{len(results_with_url)}")
                resp = future.result()
                zotero_results.append((resp, i))
                resp.close()

        successes = []
        for response, i in zotero_results:
            if response.status_code == 200:
                data = response.json()
                if not data:
                    logger.warning(f"Empty response for URL: {results_with_url.loc[i, 'url']}")
                    continue
                else:
                    data = data[0]
                data['parsed_results_index'] = results_with_url.loc[i, 'index']
                successes.append(data)
                
        zotero_df = pd.json_normalize(successes)
        self._zotero_metadata = zotero_df

    def clean_zotero_metadata(self) -> pd.DataFrame:
        """
        Clean the metadata df from the Zotero translation server

        Returns:
            Dataframe containing cleaned Zotero metadata table
        """
        def parse_dates(date):
            # Handle special cases with zeros for month and/or day
            if isinstance(date, str):
                # Match patterns like YYYY/00/00 or YYYY/MM/00
                year_month_day_zeros = re.match(r'(\d{4})/(\d{2})/(\d{2})', date)
                if year_month_day_zeros:
                    year, month, day = year_month_day_zeros.groups()
                    
                    # If both month and day are 00, make it January 1 of that year
                    if month == '00' and day == '00':
                        return pd.to_datetime(f"{year}-01-01")
                    
                    # If only day is 00, make it the first of the given month and year
                    elif day == '00' and month != '00':
                        return pd.to_datetime(f"{year}-{month}-01")
            
            formats = [
                '%Y-%m-%d', # "2023-01-05"
                '%Y/%-m/%-d', # "2023/1/5"
                '%Y/%m/%d', # 2023/01/05
                '%m/%Y', # "01/2023"
                '%Y', # "2023"
                '%-m/%Y', # "1/2023"
                '%b %d, %Y', # "Jan 05, 2023"
                '%B %d, %Y', # "January 05, 2023"
                '%Y/%-m', # '2023/5'
                '%Y/%m', # '2023/05'
                '%Y-%m', # 2023-05
                '%B %Y', # 'January 2023'
                "%Y %b %d", # '2023 Jan 05',
                "%Y-%m-%dT%H:%M:%SZ", # '2023-01-05T00:00:00Z'
                "%Y %b", # '2023 Jan'
            ]
            
            for fmt in formats:
                try:
                    return pd.to_datetime(date, format=fmt)
                except ValueError:
                    continue
                
            result = pd.to_datetime(date, errors='coerce')
            if pd.notna(result):
                logger.info(f"Date '{date}' coerced to {result.isoformat()}")
            else:
                logger.warning(f"Failed to parse date '{date}'")
            return result

        

        df = self._zotero_metadata.copy()
        if 'extra' in df.columns:
            df['DOI'] = df['DOI'].combine_first(df['extra'].str.extract(self.doi_pat)[0])
        df.loc[~df['pages'].str.match(r'^\d+-\d+$', na=False), 'pages'] = np.nan
        df[['start_page', 'end_page']] = df['pages'].str.split('-', expand=True, n=1)
        df['temp_date'] = df['date'].apply(parse_dates)
        df["date"] = df.pop("temp_date")
        df['tags'] = df['tags'].map(lambda x: np.nan if x in [[],'[]'] else x)
        df["domain"] = df["url"].apply(lambda x: urlparse(x).netloc.replace("www.", "") if pd.notna(x) else x)
        lang_map = {
            "en": "en",
            "eng": "en",
            "English": "en",
            "en_US": "en",
            "en-US": "en",
            "zh": "zh",
            "swe": "sv"
        }
        df['language'] = df['language'].map(lambda x: lang_map.get(x, x))
        
        self._cleaned_zotero_metadata = df
        return df
        
    def link_metadata_to_results(self) -> pd.DataFrame:
        if not hasattr(self, '_parsed_results') or not hasattr(self, '_zotero_metadata'):
            raise ValueError("Both _parsed_results and _zotero_metadata must be available. "
                            "Run parse_search_results() and get_zotero_metadata() first.")
        
        # Use _cleaned_zotero_metadata if available, otherwise use _zotero_metadata
        metadata_df = getattr(self, '_cleaned_zotero_metadata', self._zotero_metadata)
        results_df = self._parsed_results.copy()
        
        # Merge the DataFrames on parsed_results_index
        merged_df = results_df.merge(
            metadata_df.set_index("parsed_results_index"),
            left_index=True,
            right_index=True,
            how='left'
        )
        merged_df = (
            merged_df.rename(columns={"domain_x": "domain", "title_x": "title", "url_x": "url"})
            .drop(columns=["domain_y", "title_y", "url_y"])
        )
        merged_df['doi'] = merged_df['doi'].str.extract("doi.org/(.*)")[0].combine_first(merged_df.pop('DOI'))
        merged_df['doi'] = merged_df['doi'].str.extract(r'(10\..*)')[0].str.lower()
        self._cleaned_zotero_metadata = merged_df
        return self._cleaned_zotero_metadata

    async def complete_search_workflow(self, search_query: str) -> pd.DataFrame:
        """
        Execute a complete search workflow including getting search results, parsing them,
        retrieving and cleaning metadata, and enriching the results.
        
        Args:
            search_query: The search query string to use for Google Scholar
            
        Returns:
            DataFrame containing the final enriched and cleaned results
        """
        self.get_search_results(search_query)
        self.parse_search_results()
        self.get_zotero_metadata()
        self.clean_zotero_metadata()
        self.link_metadata_to_results()
        await self.enrich_metadata()
        
        return self.results_df

    def __del__(self):
        """Cleanup method to stop the API gateway when the scraper is destroyed."""
        if hasattr(self, 'gateway'):
            self.gateway.shutdown()


    async def enrich_metadata(self):
        """
        Enrich the _cleaned_zotero_metadata with data from all available sources:
        JSTOR, SSRN, CrossRef, and OpenAlex.
        
        Returns:
            DataFrame with enriched metadata
        """
        if not hasattr(self, '_cleaned_zotero_metadata'):
            raise ValueError("_cleaned_zotero_metadata not available. Run clean_zotero_metadata() first.")
        
        from .enrichment import MetadataEnricher
        self.enricher = MetadataEnricher(headers=self.headers)
        self.results_df = await self.enricher.enrich_metadata(self._cleaned_zotero_metadata)
        
        # Store enrichment statistics for easy access
        self.enrichment_stats = self.enricher.enrichment_stats
        
        return self.results_df
    


    

    async def parse_with_openai(self, results: Union[BeautifulSoup, List[BeautifulSoup]], model: str = "gpt-4") -> List[Dict]:
        """
        Parse Google Scholar results using OpenAI's structured output capabilities.
        This is an experimental feature that must be enabled with use_openai=True when initializing the scraper.
        
        Args:
            results: BeautifulSoup object or list of BeautifulSoup objects containing search results
            model: OpenAI model to use for parsing
            
        Returns:
            List of dictionaries containing parsed results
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
