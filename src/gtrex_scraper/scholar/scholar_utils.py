"""
scholar_utils.py

Contains utility functions for the Google Scholar Fetcher module.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from titlecase import titlecase

from gtrex_scraper.utils import extract_doi, extract_domain, setup_logger

if TYPE_CHECKING:
    from .scholar_models import (
        ResultCollection,
        ScholarPageResponse,
        ScholarResult,
    )

import re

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
    
    def parse_responses(self, responses: list[ScholarPageResponse]) -> ResultCollection:
        """Parse multiple responses into a collection of results."""
        from .scholar_models import ResultCollection
        
        all_results = []
        
        for response in responses:
            soup = BeautifulSoup(response.html, parse_only=self.STRAINER, features="lxml")
            page_results = self.parse_result_page(soup)
            
            for result in page_results:
                result.page_number = response.page_number
                result.query = response.query.query
                result.directory = str(response.query.output_dir)
            
            all_results.extend(page_results)
            
        collection = ResultCollection(
            results=all_results,
            query=responses[0].query,
            total_results=len(all_results)
        )
        
        return collection

    def parse_result_page(self, soup: BeautifulSoup) -> list[ScholarResult]:
        """Parse a page of search results into ScholarResult objects directly."""
        parsed_data = []
        for result in soup.find_all("div", class_="gs_r gs_or gs_scl"):
            scholar_result = self.parse_single_entry(result)
            parsed_data.append(scholar_result)
        return parsed_data
    
    def parse_single_entry(self, result) -> ScholarResult:
        """Parse a single search result entry directly into a ScholarResult."""
        from .scholar_models import ScholarResult

        id_ = result['data-cid']

        title_tag = result.find("h3", class_="gs_rt")
        title = ''
        url = None
        if title_tag:
            if not title_tag.a:
                title = title_tag.text.replace("[CITATION][C]", '').strip()
            else:
                title = title_tag.a.text.strip()
                url = title_tag.a["href"]
        if title:
            title = titlecase(title)
        authors_source = None
        description = None
        cited_by_count = None
        cited_by_url = None
        pdf_url = None
        cached_url = None
        domain = None
        doi = None
        alternative_url = None

        author_source_tag = result.find("div", class_="gs_a")
        if author_source_tag:
            authors_source = author_source_tag.text

        description_tag = result.find("div", class_="gs_rs")
        if description_tag:
            description = description_tag.text

        cited_by_tag = result.find("a", href=lambda x: x and "cites=" in x)
        if cited_by_tag:
            try:
                cited_by_count = int(cited_by_tag.text.replace('Cited by ', ''))
            except (ValueError, AttributeError):
                cited_by_count = None
            cited_by_url = "https://scholar.google.com" + cited_by_tag["href"]

        other_links = result.find_all("a", href=True)
        other_links_dict = {
            link.text: link["href"]
            for link in other_links
            if link.text not in ("Save", "Cite")
        }

        if url:
            url = re.sub(r'([&?])pq-origsite=gscholar&?', r'\1', url).rstrip('?&')
            doi_candidate = extract_doi(url)
            if doi_candidate:
                doi = f"https://doi.org/{doi_candidate}"
            domain = extract_domain(url)

        if isinstance(other_links_dict, dict):
            for key, value in other_links_dict.items():
                if '[PDF]' in key or (isinstance(value, str) and 'viewcontent' in value.lower()):
                    pdf_url = value
                    break

            cached = other_links_dict.get("Cached") or other_links_dict.get("View as HTML")
            if cached:
                cached_url = f"https://scholar.googleusercontent.com/scholar?q=cache:{id_}:scholar.google.com"

            for key, value in other_links_dict.items():
                if match := re.search(r'All (\d+) versions', key, re.IGNORECASE):
                    num = int(match.group(1))
                    new_num = num if num != 20 else 21
                    alternative_url = f"https://scholar.google.com{re.sub(r'num=\d+', f'num={new_num}', value)}"
                    break

        return ScholarResult(
            id=id_,
            title=title,
            url=url,
            authors_source=authors_source,
            description=description,
            cited_by_count=cited_by_count,
            cited_by_url=cited_by_url,
            pdf_url=pdf_url,
            cached_url=cached_url,
            domain=domain,
            doi=doi,
            alternative_url=alternative_url
        )