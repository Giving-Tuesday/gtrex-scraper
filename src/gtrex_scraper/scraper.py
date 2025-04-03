import asyncio
import json
import os
import re
from concurrent.futures import as_completed
from typing import Dict, List, Optional
from urllib.parse import unquote, urlparse

import numpy as np
import openai
import pandas as pd
import requests
from bs4 import BeautifulSoup, SoupStrainer
from dotenv import load_dotenv
from requests_futures.sessions import FuturesSession
from requests_ip_rotator import EXTRA_REGIONS, ApiGateway
from tqdm import tqdm


class GoogleScholarScraper:
    def __init__(self):
        load_dotenv()
        
        # Check AWS credentials for ApiGateway
        if not os.getenv('AWS_ACCESS_KEY_ID'):
            raise EnvironmentError("AWS_ACCESS_KEY_ID environment variable is required but not set")
        if not os.getenv('AWS_SECRET_ACCESS_KEY'):
            raise EnvironmentError("AWS_SECRET_ACCESS_KEY environment variable is required but not set")
            
        # Check OpenAI API key
        if not os.getenv('OPENAI_API_KEY'):
            raise EnvironmentError("OPENAI_API_KEY environment variable is required but not set")
            
        self.gateway = ApiGateway("https://scholar.google.com", regions=EXTRA_REGIONS)
        self.gateway.start()
        self.client = openai.AsyncClient()
        self.article_citation_id_pat = re.compile(r"&d=(\d+)")
        self.author_citation_id_pat = re.compile(r"/citations\?user=(.*?)&")
        self.doi_pat = re.compile(r"(10\.[^/]*(?:/[^/]*)?)")
        self.num_results_pat = re.compile(r"(\d{1,3}(?:[.,]\d{3})*) results")
        self.url = 'https://scholar.google.com/scholar'
        self.headers = {
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        }
        self.strainer = SoupStrainer("div", id='gs_res_ccl')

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



    async def parse_results_with_openai(
        self, 
        results: BeautifulSoup, 
        model: str = "gpt-4"
    ) -> List[Dict]:
        """
        Parse Google Scholar results using OpenAI's structured output capabilities.
        
        Args:
            results: BeautifulSoup object containing search results
            model: OpenAI model to use for parsing
            
        Returns:
            List of dictionaries containing parsed results
        """
        tasks = [
            self._parse_single_result(result, self.client, model)
            for result in results.find_all("div", class_="gs_r gs_or gs_scl")
        ]
        
        parsed_results = await asyncio.gather(*tasks)
        return [result for result in parsed_results if result is not None]

    async def _parse_single_result(
        self, 
        article_div: BeautifulSoup, 
        openai_client: openai.AsyncClient, 
        model: str = "gpt-4"
    ) -> Optional[Dict]:
        """Parse a single Google Scholar result using OpenAI."""
        author_div = article_div.find("div", class_="gs_a")
        description_div = article_div.find("div", class_="gs_rs")
        
        # Extract author citation IDs
        author_info = []
        if author_div:
            for author_tag in author_div.find_all("a", href=True):
                if match := self.author_citation_id_pat.search(author_tag['href']):
                    author_info.append({
                        'name': author_tag.text,
                        'citation_id': match.group(1)
                    })
        
        content = f"""
Author Information:
{author_div.get_text() if author_div else ''}
Author Citation IDs: {json.dumps(author_info) if author_info else '[]'}

Description:
{description_div.get_text() if description_div else ''}
"""
        
        params = {
            "model": model,
            "messages": [
                {"role": "system", "content": """You are a scholarly article parser specialized in extracting author information from Google Scholar results.
From the provided author information and description text, extract:
1. Author names and their citation IDs (found in href attributes as "/citations?user=CITATION_ID&")
   - Example: from href="/citations?user=fK_zzqgAAAAJ&", extract "fK_zzqgAAAAJ"
2. Publication year (typically in parentheses)
3. Publication Journal (journal/conference name, typically after authors and before year)
4. Publisher (typically the last item in the description, after the year)"""},
                {"role": "user", "content": content}
            ],
            "functions": [{
                "name": "parse_scholar_result",
                "description": "Extract structured information from a Google Scholar result",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "authors": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string", "description": "Author's name"},
                                    "citation_id": {"type": "string", "description": "Author's Google Scholar citation ID (if available)"}
                                },
                                "required": ["name"]
                            },
                            "description": "List of authors"
                        },
                        "year": {"type": "integer", "description": "Year of publication"},
                        "publication_venue": {"type": "string", "description": "Journal, conference, or other publication venue"},
                        "publisher": {"type": "string", "description": "Publisher name, typically found at the end of the description"}
                    },
                    "required": ["authors", "year", "publication_venue", "publisher"]
                }
            }],
            "function_call": {"name": "parse_scholar_result"}
        }
        
        if model != "o1":
            params["temperature"] = 0
            
        try:
            response = await openai_client.chat.completions.create(**params)
            if response.choices and response.choices[0].message.function_call:
                parsed = json.loads(response.choices[0].message.function_call.arguments)
                parsed['id'] = article_div.get('data-cid', '')
                return parsed
        except (json.JSONDecodeError, Exception):
            return None

    def _parse_result_page(self, page_soup: BeautifulSoup) -> List[Dict]:
        """Parse a single page of Google Scholar results."""
        parsed_data = []
        page_number = getattr(page_soup, 'page_number', -1)

        for result in page_soup.find_all("div", class_="gs_r gs_or gs_scl"):
            entry = {'page_number': page_number}

            # Extract the title and link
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

            # Extract the author(s) and source
            author_source_tag = result.find("div", class_="gs_a")
            if author_source_tag:
                entry["authors_source"] = author_source_tag.text
                if author_url := author_source_tag.find("a", href=True):
                    entry['author_citation_id'] = self.author_citation_id_pat.search(
                        author_url['href']).group(1)
                else:
                    entry['author_citation_id'] = np.nan
                    
            # Extract the description
            description_tag = result.find("div", class_="gs_rs")
            if description_tag:
                entry["description"] = description_tag.text

            # Extract citation count
            cited_by_tag = result.find("a", href=lambda x: x and "cites=" in x)
            if cited_by_tag:
                entry["cited_by"] = cited_by_tag.text

            # Extract other available links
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
        total_results = self._get_total_results(search_term)
        total_results = min(total_results, 1000) # Google Scholar caps at 1000
        if total_results == 0:
            print("No results found")
            return []
            
        print(f"Found {total_results} results")
        num_pages = (total_results + 19) // 20  # Ceiling division to get number of pages
        
        params_list = [{
            'hl': 'en',
            'as_sdt': '0,5',
            'num': '21',  # max results per page is 20, but setting it exactly at 20 triggers a captcha
            'q': search_term,
            'oq': '',
            'start': str(x)
        } for x in range(0, num_pages * 20, 20)]
        
        search_results = []
        failed_params = []
        
        # First attempt
        with FuturesSession(max_workers=20) as session:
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
                        search_results.append(resp)
                except Exception:
                    page_num = futures_to_index[future]
                    failed_params.append((params_list[page_num], page_num))
                progress_bar.update(1)
            progress_bar.close()
        
        # Retry failed requests
        if failed_params:
            print(f"\nRetrying {len(failed_params)} failed requests...")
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
                            search_results.append(resp)
                            successful_retries += 1
                    except Exception:
                        continue
                    retry_progress.update(1)
                retry_progress.close()
            print(f"\nSuccessfully retried {successful_retries} out of {len(failed_params)} failed requests")
                    
        # Convert responses to soup objects and add page number attribute
        soups = []
        for page_response in search_results:
            soup = BeautifulSoup(page_response.text, parse_only=self.strainer, features="lxml")
            soup.page_number = page_response.page_number  # Transfer page number from response to soup
            soups.append(soup)

        self.search_results = soups

    def parse_search_results(self) -> pd.DataFrame:
        """
        Parse search results into a pandas DataFrame.
            
        Returns:
            pandas DataFrame containing parsed search results
        """
        dfs = [pd.DataFrame(self._parse_result_page(page_response)) 
               for page_response in self.search_results]
        df = pd.concat(dfs, ignore_index=True)
        mask = df['id'].isna()
        df = pd.concat([df[mask], df[~mask].drop_duplicates(subset=['id', 'link'])]).reset_index(drop=True)
        df['doi'] = df['link'].str.extract(self.doi_pat)
        df['cited_by'] = df['cited_by'].str.replace("Cited by ",'').astype(float)
        df["domain"] = df["link"].apply(lambda x: urlparse(x).netloc.replace("www.", "") if pd.notna(x) else x)
        df['doi'] = df['doi'].apply(lambda x: f"https://doi.org/{x}" if pd.notna(x) else None)
        df['url'] = df['doi'].fillna(df['link'])
        self.parsed_results = df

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
        # results_with_doi = self.parsed_results.dropna(subset=['doi']).reset_index(drop=True)
        results_with_url = self.parsed_results.dropna(subset=['url']).reset_index(drop=True)
        with FuturesSession(max_workers=10) as session:
            for i, row in results_with_url.iterrows():
                if i % 100 == 0:
                    print(f"{i}/{len(results_with_url)}")
                # futures = [session.post('http://127.0.0.1:1969/search', 
                #                      headers={'Content-Type': 'text/plain'}, 
                #                      data=row['doi'])]
                futures = [session.post('http://127.0.0.1:1969/web', 
                                     headers={'Content-Type': 'text/plain'}, 
                                     data=row['url'])]
                for future in as_completed(futures):
                    resp = future.result()
                    zotero_results.append(resp)
                    resp.close()
                    
        successes = [response.json()[0] for response in zotero_results if response.status_code == 200]
        zotero_df = pd.json_normalize(successes)
        self.zotero_metadata = zotero_df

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
            ]
            for fmt in formats:
                try:
                    return pd.to_datetime(date, format=fmt)
                except ValueError:
                    continue
            return pd.NaT  # Return NaT for unparseable dates
        

        df = self.zotero_metadata.copy()
        df['DOI'] = df['DOI'].combine_first(df['extra'].str.extract(self.doi_pat)[0])
        df[['start_page', 'end_page']] = df['pages'].str.split('-', expand=True)
        df['temp_date'] = df['date'].apply(parse_dates)
        self.failed_dates = df.loc[df['temp_date'].isna(),'date'].dropna().unique().tolist()
        if self.failed_dates:
            print(f"Failed to parse the following dates:\n{chr(10).join(self.failed_dates)}")
        df["date"] = df.pop("temp_date")
        df['tags'] = df['tags'].map(lambda x: np.nan if x in [[],'[]'] else x)

        df["domain"] = df["url"].apply(lambda x: urlparse(x).netloc.replace("www.", "") if pd.notna(x) else x)
        
        self.cleaned_zotero_metadata = df
        return df

    def __del__(self):
        """Cleanup method to stop the API gateway when the scraper is destroyed."""
        if hasattr(self, 'gateway'):
            self.gateway.shutdown()
