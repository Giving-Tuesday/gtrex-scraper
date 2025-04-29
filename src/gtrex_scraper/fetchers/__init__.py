"""
Fetchers Module - Content retrieval components for the GTRex Scraper

This module contains components responsible for retrieving content from various
sources, such as web pages, PDFs, and APIs. Each fetcher implements a common
interface for fetching content from a specific source or using a specific method.

Key Components:
- BaseFetcher: Abstract base class defining the fetcher interface
- HttpFetcher: Fetches content via standard HTTP requests
- PlaywrightFetcher: Fetches content using Playwright for JavaScript-heavy sites
- CurlFetcher: Fetches content using [curl_cffi](https://github.com/lexiforest/curl_cffi)
- FallbackFetcher: Tries multiple fetchers in sequence until one succeeds
- FetcherFactory: Creates appropriate fetcher instances based on content type
"""

from .base_fetcher import BaseFetcher
from .caching_fetcher_factory import CachingFetcherFactory
from .curl_fetcher import CurlFetcher
from .fallback_fetcher import FallbackFetcher
from .fast_playwright_fetcher import FastPlaywrightFetcher
from .fetcher_factory import FetcherFactory
from .http_fetcher import HttpFetcher
from .playwright_fetcher import PlaywrightFetcher

__all__ = [
    "BaseFetcher",
    "HttpFetcher",
    "PlaywrightFetcher",
    "CurlFetcher",
    "FallbackFetcher",
    "FetcherFactory",
    "CachingFetcherFactory",
    "FastPlaywrightFetcher",
]
