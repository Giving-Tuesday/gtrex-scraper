"""
A specialized extractor for fetching and cleaning metadata from the Zotero translation server.
This extractor handles communication with the locally running translation server
and processes the returned data.
"""

import asyncio
import html
import re
from typing import Any
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd

from gtrex_scraper.core.priorities import PRIORITY_ZOTERO
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import has_value, is_empty_or_nan

from ..utils import setup_logger
from .base_extractor import BaseExtractor, handle_extractor_exceptions

logger = setup_logger(name=__name__)

class ZoteroExtractor(BaseExtractor):
    """
    Extractor that communicates with the Zotero translation server to fetch
    metadata for academic publications.

    """
    IO_BOUND = True
    PRIORITY = PRIORITY_ZOTERO
    LANGUAGE_MAP = {
        "en": "en", "eng": "en", "English": "en", "en_US": "en", "en-US": "en",
        "zh": "zh", "swe": "sv"
    }

    DATE_FORMATS = [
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
    DOI_PAT = re.compile(r"(10\.[^/]*(?:/[^/]*)?)")
    
    @classmethod
    async def extract_batch(cls, urls_or_df, translation_server_url: str = "http://127.0.0.1:1969", max_workers: int = 10) -> pd.DataFrame:
        """
        Extract metadata for multiple URLs in parallel using async HTTP requests.
        
        Args:
            urls_or_df: Either a list of URLs or a DataFrame with a 'url' column
            translation_server_url: URL of the local Zotero translation server
            max_workers: Maximum number of concurrent requests
            
        Returns:
            pd.DataFrame: DataFrame containing metadata for all URLs
        """
        # Check if Zotero translation server is running
        try:
            async with httpx.AsyncClient() as client:
                await client.get(translation_server_url)
        except httpx.ConnectError:
            raise ConnectionError(f"Zotero translation server is not running at {translation_server_url}. "
                                "Start it with 'npm start' in the translation-server directory") from __name__
        
        # Convert DataFrame to list of URLs if needed
        if isinstance(urls_or_df, pd.DataFrame):
            # If it's a DataFrame, extract the URLs and keep track of the original indices
            df = urls_or_df.copy()
            urls_with_indices = [(url, i) for i, url in df['url'].dropna().items() if isinstance(url, str)]
            urls = [url for url, _ in urls_with_indices]
            indices = [i for _, i in urls_with_indices]
        else:
            # If it's a list of URLs, use them directly
            urls = urls_or_df
            indices = list(range(len(urls)))
        
        # Filter out non-string URLs
        valid_urls = [(i, url) for i, url in zip(indices, urls, strict=False) if isinstance(url, str) and url]
        
        if not valid_urls:
            return pd.DataFrame()
            
        indices = [i for i, _ in valid_urls]
        urls = [url for _, url in valid_urls]
        
        total_urls = len(urls)
        logger.info(f"Processing {total_urls} URLs with Zotero translation server")
        
        # Create a semaphore to limit concurrent requests
        semaphore = asyncio.Semaphore(max_workers)
        results = []
        
        # Define the async request function
        async def fetch_url(i, url):
            async with semaphore:
                try:
                    async with httpx.AsyncClient() as client:
                        response = await client.post(
                            f"{translation_server_url}/web",
                            headers={'Content-Type': 'text/plain'},
                            content=url.encode('utf-8'),
                            timeout=30.0
                        )
                        
                        if response.status_code == 200:
                            data = response.json()
                            if data:
                                zotero_data = data[0]
                                # Add index to link back to original data
                                zotero_data['original_index'] = i
                                zotero_data['url'] = url
                                return {"success": True, "data": zotero_data}
                except Exception as e:
                    logger.debug(f"Error fetching {url}: {str(e)}")
                
                return {"success": False}
        
        # Create tasks for all URLs
        tasks = [fetch_url(i, url) for i, url in zip(indices, urls, strict=False)]
        
        # Process results as they complete
        successful_urls = 0
        processed_urls = 0
        
        for future in asyncio.as_completed(tasks):
            result = await future
            processed_urls += 1
            
            if result["success"]:
                results.append(result["data"])
                successful_urls += 1
            
            # Log progress every 10% or at least every 10 URLs
            log_interval = max(total_urls // 10, 10)
            if processed_urls % log_interval == 0 or processed_urls == total_urls:
                logger.info(f"Processed {processed_urls}/{total_urls} URLs ({processed_urls/total_urls:.0%})")
        
        # Log final summary
        logger.info(f"Completed processing {total_urls} URLs: {successful_urls} successful, {total_urls - successful_urls} failed")
        
        if not results:
            return pd.DataFrame()
            
        # Convert to DataFrame
        df = pd.json_normalize(results)
        if 'doi' not in df.columns and 'DOI' in df.columns:
            df['doi'] = df['DOI']
            df = df.drop(columns=['DOI'])

        if 'extra' in df.columns and 'doi' in df.columns:
            df['doi'] = df['doi'].combine_first(df['extra'].str.extract(cls.DOI_PAT)[0])
        
        # Parse dates
        if 'date' in df.columns:
            df['date'] = df['date'].apply(cls._parse_date)
        
        if 'doi' in df.columns:
            # Extract the DOI number without the URL prefix for DOIs that are URLs
            mask = df['doi'].notna() & df['doi'].str.startswith(('https://', 'http://'))
            if mask.any():
                df.loc[mask, 'doi'] = df.loc[mask, 'doi'].str.extract(cls.DOI_PAT)[0].str.lower()
        
        # Parse pages
        if 'pages' in df.columns:
            # Only process rows with valid page ranges (digits-digits)
            mask = df['pages'].notna() & df['pages'].str.match(r'^\d+-\d+$')
            if mask.any():
                # Split pages into start and end
                df[['start_page', 'end_page']] = df.loc[mask, 'pages'].str.split('-', expand=True, n=1)
        
        # Extract domain
        if 'url' in df.columns:
            df['domain'] = df['url'].apply(lambda x: urlparse(x).netloc.replace("www.", "") if pd.notna(x) else x)
        
        # Normalize language codes
        if 'language' in df.columns:
            df['language'] = df['language'].map(lambda x: cls.LANGUAGE_MAP.get(x, x) if pd.notna(x) else x)
        
        if 'tags' in df.columns:
            df['tags'] = df['tags'].map(lambda x: np.nan if x in [[],'[]'] else x)
            df['tags'] = df['tags'].map(lambda keywords: [keyword['tag'].strip() for keyword in keywords] if isinstance(keywords, list) else keywords)

        # HTML decode text fields
        for col in df.columns:
            if df[col].dtype == 'object':  # Only process string columns
                df[col] = df[col].apply(lambda x: html.unescape(x) if isinstance(x, str) else x)
        
        return df

    @staticmethod
    def link_to_search_results(search_df, zotero_df):
        """
        Link Zotero metadata back to the original search results DataFrame.
        
        Args:
            search_df: DataFrame from search results (e.g., GoogleScholarFetcher)
            zotero_df: DataFrame from ZoteroExtractor.extract_batch()
            
        Returns:
            DataFrame with merged metadata
        """
        # Reset index on search_df to match original_index in zotero_df
        search_df_with_index = search_df.reset_index().rename(columns={'index': 'original_index'})
        
        # Merge on original_index
        merged_df = search_df_with_index.merge(
            zotero_df,
            on='original_index',
            how='left',
            suffixes=('', '_zotero')
        )
        
        # Handle column conflicts for specific columns (from old code)
        if 'domain_zotero' in merged_df.columns:
            merged_df = merged_df.rename(columns={"domain": "domain", "title": "title", "url": "url"})
            merged_df = merged_df.drop(columns=["domain_zotero", "title_zotero", "url_zotero"], errors='ignore')
        
        # Resolve remaining column conflicts
        for col in merged_df.columns:
            if col.endswith('_zotero'):
                base_col = col.replace('_zotero', '')
                if base_col in merged_df.columns:
                    mask_use_zotero = merged_df[base_col].isna() & merged_df[col].notna()
                    merged_df.loc[mask_use_zotero, base_col] = merged_df.loc[mask_use_zotero, col]
        
        # Drop the _zotero columns
        merged_df = merged_df[[col for col in merged_df.columns if not col.endswith('_zotero')]]
        
        # Clean DOI fields (from the old code)
        if 'DOI' in merged_df.columns:
            if 'doi' in merged_df.columns:
                # Extract DOI from doi.org URLs
                doi_extracted = merged_df['doi'].str.extract("doi.org/(.*)")[0]
                # Combine with DOI field, preferring the extracted value when available
                merged_df['doi'] = doi_extracted.combine_first(merged_df.pop('DOI'))
            else:
                merged_df['doi'] = merged_df.pop('DOI')
                
            # Extract just the DOI number (10.xxxx/xxxx)
            if 'doi' in merged_df.columns and merged_df['doi'].notna().any():
                merged_df['doi'] = merged_df['doi'].str.extract(r'(10\..*)')[0].str.lower()
        
        return merged_df
    
    def __init__(self, translation_server_url: str = "http://127.0.0.1:1969"):
        """
        Initialize the Zotero extractor.
        
        Args:
            translation_server_url: URL of the local Zotero translation server
        """
        self.translation_server_url = translation_server_url
        
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Check if this extractor can extract metadata from the given content.
        For Zotero extractor, we can extract from any web URL.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if the extractor can handle this content
        """
        # Get URL from article_metadata
        url = fetcher_response.article_metadata.get("url", "")
        
        # Zotero translation server can attempt to extract metadata from any web URL
        return bool(url) and url.startswith(('http://', 'https://'))
    
    @handle_extractor_exceptions
    async def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata using the Zotero translation server.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        # Get URL from article_metadata
        url = fetcher_response.article_metadata.get("url", "")
        if not url:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"MissingURLError": "No URL provided in metadata"}]
            )
            
        # Try to contact the Zotero translation server
        response = await self._async_request(
            f"{self.translation_server_url}/web",
            method="POST",
            headers={'Content-Type': 'text/plain'},
            data=url.encode('utf-8')
        )
        
        if response.status_code == 200:
            data = response.json()
            if data:
                zotero_data = data[0]  # First result
                
                # Clean and transform the data
                cleaned_data = self._clean_zotero_data(zotero_data)
                
                # Add additional information from article_metadata
                cleaned_data.update({
                    k: v for k, v in fetcher_response.article_metadata.items() 
                    if k not in cleaned_data or is_empty_or_nan(cleaned_data[k])
                })
                
                return self.create_response(fetcher_response=fetcher_response, metadata=cleaned_data)
                
        # Return error response on failure
        return self.create_response(
            fetcher_response=fetcher_response,
            errors=[{"ZoteroError": "No data returned from Zotero translation server"}]
        )
    
    async def _async_request(self, url, method="GET", **kwargs):
        """
        Make an async HTTP request using HTTPX.
        
        Args:
            url: The URL to request
            method: HTTP method (GET, POST, etc.)
            **kwargs: Additional arguments to pass to the request
            
        Returns:
            httpx.Response: The HTTP response
        """
        async with httpx.AsyncClient() as client:
            if method.upper() == "GET":
                return await client.get(url, **kwargs)
            elif method.upper() == "POST":
                return await client.post(url, **kwargs)
            else:
                return await client.request(method, url, **kwargs)
    
    def _clean_zotero_data(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Clean and transform Zotero metadata.
        
        Args:
            data: Raw Zotero metadata
            
        Returns:
            Dict[str, Any]: Cleaned metadata
        """
        # Copy to avoid modifying the original
        cleaned = dict(data)
                
        if cleaned.get("tags"):
            cleaned['tags'] = [keyword['tag'].strip() for keyword in cleaned['tags']]

        # Parse dates
        if 'date' in cleaned:
            cleaned['date'] = self.__class__._parse_date(cleaned['date'])
        
        # Clean DOI
        if has_value(cleaned.get('DOI')):
            # Extract the DOI number without the URL prefix
            if cleaned['DOI'].startswith(('https://', 'http://')):
                cleaned['doi'] = self.DOI_PAT.search(cleaned['DOI']).group(1).lower() if self.DOI_PAT.search(cleaned['DOI']) else cleaned['DOI']
            else:
                cleaned['doi'] = cleaned['DOI']
            cleaned.pop('DOI', None)
        
        # Parse pages
        if has_value(cleaned.get("pages")):
            if isinstance(cleaned['pages'], str) and re.match(r'^\d+-\d+$', cleaned['pages']):
                start, end = cleaned['pages'].split('-', 1)
                cleaned['start_page'] = start
                cleaned['end_page'] = end
        
        # Extract domain
        if 'url' in cleaned:
            cleaned['domain'] = urlparse(cleaned['url']).netloc.replace("www.", "")
        
        # Normalize language codes
        if 'language' in cleaned:
            if cleaned['language'] in self.LANGUAGE_MAP:
                cleaned['language'] = self.LANGUAGE_MAP[cleaned['language']]
        
        
        # HTML decode any text fields
        for key, value in cleaned.items():
            if isinstance(value, str):
                cleaned[key] = html.unescape(value)
        
        return cleaned
    
    @classmethod
    def _parse_date(cls, date_str):
        """
        Parse date string to a standard format.
        
        Args:
            date_str: Date string to parse
            
        Returns:
            Parsed date (pd.Timestamp) or original string if parsing fails
        """
        # Handle special cases with zeros for month and/or day
        if isinstance(date_str, str):
            # Match patterns like YYYY/00/00 or YYYY/MM/00
            year_month_day_zeros = re.match(r'(\d{4})/(\d{2})/(\d{2})', date_str)
            if year_month_day_zeros:
                year, month, day = year_month_day_zeros.groups()
                
                # If both month and day are 00, make it January 1 of that year
                if month == '00' and day == '00':
                    return pd.to_datetime(f"{year}-01-01")
                
                # If only day is 00, make it the first of the given month and year
                elif day == '00' and month != '00':
                    return pd.to_datetime(f"{year}-{month}-01")
        
        
        for fmt in cls.DATE_FORMATS:
            try:
                return pd.to_datetime(date_str, format=fmt)
            except (ValueError, TypeError):
                continue
            
        result = pd.to_datetime(date_str, errors='coerce')
        if pd.notna(result):
            logger.info(f"Date '{date_str}' coerced to {result.isoformat()}")
        else:
            logger.warning(f"Failed to parse date '{date_str}'")
        return result
