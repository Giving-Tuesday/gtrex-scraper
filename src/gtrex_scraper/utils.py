import asyncio
import re
from itertools import cycle
from pathlib import Path
from urllib.parse import urlparse, quote

import aiohttp
import pandas as pd
import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests
from Levenshtein import jaro, jaro_winkler, ratio
from requests_ip_rotator import ApiGateway
from titlecase import titlecase

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_DIR / "documents"



def proxify(site: str, rows):
    if not site.startswith("https://"):
        site = 'https://' + site

    gateway = ApiGateway(site=site)
    gateway.start()

    round_robin = cycle(gateway.endpoints)
    stage = "/ProxyStage"

    def proxy_url_round_robin(original_url):
        parsed = urlparse(original_url)
        proxy_host = next(round_robin)
        return f"https://{proxy_host}{stage}{parsed.path}?{parsed.query}"

    new_rows = [dict(row, proxy_url=proxy_url_round_robin(row['url'])) for row in rows]

    return new_rows

def compare_cols(df,col_x,col_y):
    
    f = df[(df[col_x].notna()) & (df[col_y].notna()) & (df[col_x] != df[col_y])][[col_x, col_y]]
    f[col_x] = f[col_x].map(titlecase)

    f['jaro'] = f.apply(lambda row: jaro(row[col_x], row[col_y]), axis=1)
    f['levenshtein'] = f.apply(lambda row: ratio(row[col_x], row[col_y]), axis=1)
    f['jaro_winkler'] = f.apply(lambda row: jaro_winkler(row[col_x], row[col_y]), axis=1)
    f['score_range'] = f[[ 'jaro', 'levenshtein', 'jaro_winkler' ]].max(axis=1) - f[[ 'jaro', 'levenshtein', 'jaro_winkler' ]].min(axis=1)
    f[col_x] = f[col_x].str.lower()
    f[col_y] = f[col_y].str.lower()
    return f




async def validate_dois(dois):
    async def is_valid_doi(session, doi:str):
        if not isinstance(doi, str):
            return {"doi": None,"valid": False, "error": None}

        url = doi if doi.startswith("https://") else f"https://doi.org/{doi}" 
        try:
            async with asyncio.Semaphore(10):
                async with asyncio.timeout(10):  # built-in timeout
                    async with session.get(url, allow_redirects=True) as response:
                        return {"doi": doi, "valid": bool(response.history), "error": None}
        except Exception as e:
            return {"doi": doi, "valid": False, "error": str(e)}

    async with aiohttp.ClientSession() as session:
        tasks = [is_valid_doi(session, doi) for doi in dois]
        return await asyncio.gather(*tasks)


def arxiv_url_to_doi(arxiv_url: str) -> str | None:
    """
    Convert an arXiv URL to a DOI URL.
    
    Args:
        arxiv_url: The arXiv URL to convert
        
    Returns:
        DOI URL or the original URL if conversion fails
    """
    match = re.search(r'arxiv\.org/(?:abs|pdf)/([\w\-/\.]+)', arxiv_url)
    if match:
        arxiv_id = match.group(1)
        return f'https://doi.org/10.48550/arXiv.{arxiv_id}'
    else:
        return arxiv_url

def nature_url_to_doi(nature_url: str) -> str | None:
    """
    Convert a Nature URL to a DOI URL.
    
    Args:
        nature_url: The Nature URL to convert
        
    Returns:
        DOI URL or the original URL if conversion fails
    """
    match = re.search(r"articles/([^\/\s\:\?\&\,\)]+)", nature_url)
    if match:
        nature_id = match.group(1)
        return f"https://doi.org/10.1038/{nature_id}"
    else:
        return nature_url

def ssrn_url_to_doi(ssrn_url: str) -> str | None:
    """
    Convert an SSRN URL to a DOI URL.
    
    Args:
        ssrn_url: The SSRN URL to convert
        
    Returns:
        DOI URL or the original URL if conversion fails
    """
    match = re.search(r"abstract[_]?id=(\d+)", ssrn_url)
    if match:
        abstract_id = match.group(1)
        return f"https://doi.org/10.2139/ssrn.{abstract_id}"
    else:
        return ssrn_url

def pmid_to_doi(pmids):
    """
    Convert PubMed IDs to DOIs.
    
    Args:
        pmids: List of PubMed IDs or DataFrame with 'domain' and 'link' columns
        
    Returns:
        Dictionary mapping PubMed IDs to DOIs
    """
    if isinstance(pmids, pd.DataFrame):
        pmids = pmids[pmids['domain']=='pmc.ncbi.nlm.nih.gov']['link'].str.extract(r"(PM(?:C)?\d+)")[0]
    pmid_str = ",".join(map(str, pmids))
    response = requests.get(f"https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/?tool=my_tool&email=my_email@example.com&ids={pmid_str}&format=json")
    data = response.json()['records']
    doi_map = {}
    for record in data:
        if 'doi' in record:
            if 'pmid' in record:
                doi_map[record['pmid']] = record['doi']
            if 'pmcid' in record:
                doi_map[record['pmcid']] = record['doi']
    return {id_: doi_map.get(id_) for id_ in list(pmids) if doi_map.get(id_)}
    
def clean_researchgate_url(url):
    """
    Clean a ResearchGate URL by extracting and standardizing the publication ID.
    
    Args:
        url: ResearchGate URL to clean
        
    Returns:
        Cleaned URL or the original URL if cleaning fails
    """
    if not isinstance(url, str):
        return url
    match = re.search(r"researchgate\.net.*/publication/(\d+)", url)
    if match:
        return f"https://www.researchgate.net/publication/{match.group(1)}"
    return url
    
def scrape_gscholar_cache(gscholar_cache_url:str):
    """
    Scrape text from a Google Scholar cache URL.
    
    Args:
        gscholar_cache_url: Google Scholar cache URL to scrape
        
    Returns:
        Extracted text from the cache
    """
    response=requests.get(gscholar_cache_url)
    soup = BeautifulSoup(response.text,'lxml')
    text = ' '.join([x.text for x in soup.find_all("nobr")])
    return text
