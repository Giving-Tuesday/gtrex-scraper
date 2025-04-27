"""
scholar_utils.py

Contains utility functions for the Google Scholar Fetcher module.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from gtrex_scraper.utils.logging_setup import setup_logger
from gtrex_scraper.utils.utils import extract_doi, extract_domain

if TYPE_CHECKING:
    from .scholar_models import ResultCollection

import re

import pandas as pd
from bs4 import BeautifulSoup, SoupStrainer

# Regular expression patterns
ARTICLE_CITATION_ID_DATA_CLK_PAT = re.compile(r"&d=(\d+)")
ARTICLE_CITATION_ID_PAT = re.compile(r'href="/scholar\?cites=(\d+)')
AUTHOR_CITATION_ID_PAT = re.compile(r"/citations\?user=(.*?)&")
NUM_RESULTS_PAT = re.compile(r"(\d{1,3}(?:[.,]\d{3})*) results")

def extract_total_results(html: str) -> int:
    """Extract total results count from Google Scholar HTML."""
    soup = BeautifulSoup(html, features="lxml")
    num_results_div = soup.find("div", id='gs_ab_md')
    
    if not num_results_div or "there has been an internal server error" in soup.text:
        return 0
    
    num_results_div_text = num_results_div.find("div", class_='gs_ab_mdw')
    if not num_results_div_text:
        return 0
        
    num_results_string = num_results_div_text.text
    if match := NUM_RESULTS_PAT.search(num_results_string):
        num_results = int(match.group(1).replace(',', '').replace('.', ''))
        return num_results
            
    return 0

# HTML parsing
class ResultParser:
    """Parser for Google Scholar HTML responses."""
    
    def __init__(self):
        # Set up regex patterns and BeautifulSoup strainer
        self.ARTICLE_CITATION_ID_PAT = ARTICLE_CITATION_ID_PAT
        self.ARTICLE_CITATION_ID_DATA_CLK_PAT = ARTICLE_CITATION_ID_DATA_CLK_PAT
        self.AUTHOR_CITATION_ID_PAT = AUTHOR_CITATION_ID_PAT
        self.STRAINER = SoupStrainer("div", id='gs_res_ccl')
        self.logger = setup_logger(__name__)
    
    def parse_responses(self, responses: list, query) -> ResultCollection:
        """Parse multiple responses into a collection of results."""
        # Import here to avoid circular imports
        from .scholar_models import ResultCollection
        
        # Parse each response into raw results
        all_raw_results = []
        for response in responses:
            soup = BeautifulSoup(response.html, parse_only=self.STRAINER, features="lxml")
            raw_results = self.parse_result_page(soup)
            for result in raw_results:
                result['page_number'] = response.page_number
                result['source_url'] = response.url
            all_raw_results.extend(raw_results)
            
        # Clean and transform raw results
        scholar_results = self.clean_results(all_raw_results)
        
        # Create result collection
        collection = ResultCollection(
            results=scholar_results,
            query=query,
            total_results=len(scholar_results)
        )
        
        return collection
    
    def parse_result_page(self, soup: BeautifulSoup) -> list[dict]:
        """Parse a page of search results."""
        parsed_data = []
        for result in soup.find_all("div", class_="gs_r gs_or gs_scl"):
            entry = self.parse_single_entry(result)
            parsed_data.append(entry)
        return parsed_data
    
    def parse_single_entry(self, result) -> dict:
        """Parse a single search result entry."""
        entry = {}
        entry['id'] = result['data-cid']
        
        # Parse title and link
        title_tag = result.find("h3", class_="gs_rt")
        if title_tag:
            if not title_tag.a:
                entry["title"] = title_tag.text.replace("[CITATION][C]",'').strip()  # for non-hyperlinked results
                match = self.ARTICLE_CITATION_ID_PAT.search(str(result))
                if match:
                    entry['article_citation_id'] = match.group(1)
                else:
                    entry['article_citation_id'] = None
            else:
                entry["title"] = title_tag.a.text.strip()
                entry["link"] = title_tag.a["href"]
                if 'data-clk' in title_tag.a.attrs:
                    match = self.ARTICLE_CITATION_ID_DATA_CLK_PAT.search(title_tag.a['data-clk'])
                    if match:
                        entry['article_citation_id'] = match.group(1)

        # Parse author and source
        author_source_tag = result.find("div", class_="gs_a")
        if author_source_tag:
            entry["authors_source"] = author_source_tag.text
            if author_url := author_source_tag.find("a", href=True):
                match = self.AUTHOR_CITATION_ID_PAT.search(author_url['href'])
                if match:
                    entry['author_citation_id'] = match.group(1)
                else:
                    entry['author_citation_id'] = None
            else:
                entry['author_citation_id'] = None

        # Parse description
        description_tag = result.find("div", class_="gs_rs")
        if description_tag:
            entry["description"] = description_tag.text

        # Parse cited by link
        cited_by_tag = result.find("a", href=lambda x: x and "cites=" in x)
        if cited_by_tag:
            entry["cited_by"] = cited_by_tag.text
            entry["cited_by_url"] = "https://scholar.google.com" + cited_by_tag["href"]

        # Parse other links
        other_links = result.find_all("a", href=True)
        other_links_dict = {
            link.text: link["href"] 
            for link in other_links 
            if link.text not in ("Save", "Cite")
        }
        entry["other_links"] = other_links_dict
        
        return entry
    
    def clean_results(self, raw_results: list[dict]) -> list:
        """Clean and transform raw results into ScholarResult objects."""
        # Import here to avoid circular imports
        from .scholar_models import ScholarResult
        
        # Handle empty results
        if not raw_results:
            return []
        
        # Convert to DataFrame for easier processing
        df = pd.DataFrame(raw_results)
        
        # Handle duplicate entries, using ID as a unique identifier
        if 'id' in df.columns:
            mask = df['id'].isna()
            df = pd.concat([df[mask], df[~mask].drop_duplicates(subset=['id', 'title'])]).reset_index(drop=True)
        
        # Extract additional fields
        processed_results = []
        for _, row in df.iterrows():
            data = row.to_dict()
            
            # Process URL
            if 'link' in data:
                data['url'] = data.pop('link')
                # Clean URL
                if isinstance(data['url'], str):
                    data['url'] = re.sub(r'([&?])pq-origsite=gscholar&?', r'\1', data['url']).rstrip('?&')
                    data['doi'] = extract_doi(data['url'])
                    if data['doi']:
                        data['doi'] = f"https://doi.org/{data['doi']}"
                    data['domain'] = extract_domain(data['url'])
            
            # Process cited by count
            if 'cited_by' in data and isinstance(data['cited_by'], str):
                try:
                    data['cited_by_count'] = int(data['cited_by'].replace('Cited by ', ''))
                except (ValueError, AttributeError):
                    data['cited_by_count'] = None
                
            # Process PDF and cached links
            if 'other_links' in data and isinstance(data['other_links'], dict):
                # Extract PDF URL
                for key, value in data['other_links'].items():
                    if (isinstance(key, str) and '[PDF]' in key) or \
                       (isinstance(value, str) and 'viewcontent' in value.lower()):
                        data['pdf_url'] = value
                        break
                
                # Extract cached URL
                cached = data['other_links'].get("Cached") or data['other_links'].get("View as HTML")
                if cached:
                    data['cached_url'] = cached
                
                # Extract alternative version URL
                for key, value in data['other_links'].items():
                    if isinstance(key, str) and (match := re.search(r'All (\d+) versions', key, re.IGNORECASE)):
                        num = int(match.group(1))
                        new_num = num if num != 20 else 21
                        data['alternative_url'] = f"https://scholar.google.com{re.sub(r'num=\d+', f'num={new_num}', value)}"
                        break
                
                # Remove other_links after extraction
                data.pop('other_links', None)
            
            # Format title with title case
            if 'title' in data and data['title']:
                try:
                    from titlecase import titlecase
                    data['title'] = titlecase(data['title'])
                except ImportError:
                    # If titlecase package is not available, just use the title as is
                    pass
            
            # Create ScholarResult object
            try:
                result = ScholarResult.from_dict(data)
                processed_results.append(result)
            except Exception as e:
                self.logger.error(f"Error creating ScholarResult: {e}")
                
        return processed_results