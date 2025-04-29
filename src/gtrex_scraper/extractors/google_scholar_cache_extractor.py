"""
google_scholar_cache_extractor.py

Extracts metadata from Google Scholar cached pages using AI-based extraction.
"""


import httpx

from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..utils import (
    extract_values_ai,
    get_oxylabs_proxy,
    has_value,
    is_empty_or_nan,
    setup_logger,
)
from .base_extractor import BaseExtractor

logger = setup_logger(name=__name__)

class GoogleScholarCacheExtractor(BaseExtractor):
    """
    Extractor for Google Scholar cached pages. Uses AI-based extraction to parse content.
    """
    IO_BOUND = True
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determines if this extractor can extract metadata from the given content.
        Checks if there's a cached_url in the article_metadata.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if cached_url exists and is not empty
        """
        return has_value(fetcher_response.article_metadata.get("cached_url"))

    async def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Fetches the cached URL and extracts metadata using AI-based extraction.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        try:
            cached_url = fetcher_response.article_metadata.get("cached_url")
            if is_empty_or_nan(cached_url):
                return self.create_response(errors=["No cached URL available"])
                
            logger.info(f"Fetching Google Scholar cached URL: {cached_url}")
            
            proxies = get_oxylabs_proxy()['http']
            client_kwargs = {
                "headers": {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}
            }
            if proxies:
                client_kwargs["proxy"] = proxies["http"]

            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(cached_url, follow_redirects=True, timeout=15)
                
                if response.status_code != 200:
                    logger.warning(f"Failed to fetch cached URL: {cached_url}, status code: {response.status_code}")
                    return self.create_response(errors=[f"Failed to fetch cached URL: {cached_url}, status code: {response.status_code}"])
                
                html_content = response.text
                
                # Use AI-based extraction to extract metadata
                logger.info(f"Extracting metadata from cached URL using AI: {cached_url}")
                extracted_metadata = await extract_values_ai(input_data=html_content, input_type="html", model="gpt-4.1")
                
                return self.create_response(metadata=extracted_metadata)
                
        except Exception as e:
            logger.error(f"Error extracting from cached URL {fetcher_response.article_metadata.get('cached_url')}: {str(e)}")
            return self.create_response(errors=[f"Error extracting from cached URL: {str(e)}"])
