# GTRex Scraper

A Python package for extracting, enriching, and analyzing metadata from scholarly articles across various sources.

## Overview

GTRex Scraper is a powerful tool designed to search for academic articles, extract metadata from various sources, and enrich it with additional information from external APIs. The package has been completely refactored from its previous version to provide a more modular, extensible, and maintainable architecture.

## Key Features

- Search for academic articles using Google Scholar
- Extract metadata from various sources (HTML, JSON-LD, domain-specific extractors)
- Enrich metadata with external APIs (Crossref, OpenAlex, JSTOR, SSRN)
- Handle CAPTCHAs and JavaScript-heavy websites
- Priority-based metadata merging for optimal data quality
- Backward compatibility with previous version

## Architecture

The package has been refactored from a flat structure to a modular, component-based architecture:

### Core Components

- **MetadataService**: The central facade that coordinates the entire workflow
- **ExtractionPipeline**: Manages the sequence of extractors to process content
- **EnrichmentPipeline**: Manages the sequence of enrichers to enhance metadata

### Specialized Components

- **Fetchers**: Retrieve content from URLs
  - HTTP Fetcher: Basic HTTP requests
  - Playwright Fetcher: For JavaScript-heavy sites and CAPTCHA handling
  - PDF Fetcher: For extracting content from PDFs
  - Fallback Fetcher: Tries multiple fetchers in sequence

- **Extractors**: Extract metadata from content
  - Metatag Extractor: Extracts metadata from HTML meta tags
  - JSON-LD Extractor: Extracts metadata from JSON-LD scripts
  - Zotero Extractor: Uses Zotero translation server
  - Domain-specific Extractors: Specialized for specific websites

- **Enrichers**: Enhance metadata with external APIs
  - Crossref Enricher: Academic citation metadata
  - OpenAlex Enricher: Open access academic data
  - JSTOR Enricher: Journal articles metadata
  - SSRN Enricher: Social Science Research Network data

- **Models**: Define data structures for metadata
- **Adapters**: Provide backward compatibility with the old API
- **Utils**: Utility functions and logging setup

## Installation

Clone the repository
```bash
git clone --recurse-submodules https://github.com/GivingTuesday/gtrex-scraper.git
cd gtrex-scraper
```

 Install dependencies

```
pip install poetry
poetry install
poetry run enable-widgets
```
Set up environment variables in `.env` file:

```
OXYLABS_USERNAME=
OXYLABS_PASSWORD=
OPENAI_API_KEY=
```

Apply the patch to fix compatibility with newer Node.js versions

```bash
./setup.sh
```

Start the zotero translation server
```bash
cd translation-server
npm start
```

## Basic Usage

### Searching Google Scholar

```python
from gtrex_scraper import GoogleScholarFetcher
import asyncio

# Initialize the fetcher
fetcher = GoogleScholarFetcher(use_proxy=True)

# Search for articles and parse results in one operation
async def search_and_parse():
    df = await fetcher.fetch_and_parse_search("artificial intelligence ethics")
    return df

# Run the async function
df = asyncio.run(search_and_parse())

# Display the results
print(df[['title', 'authors_source', 'cited_by', 'url']])
```

Alternatively, you can use the separate methods:

```python
import asyncio
from gtrex_scraper import GoogleScholarFetcher

# Initialize the fetcher
fetcher = GoogleScholarFetcher(use_proxy=True)

# Search for articles
async def search_scholar():
    results = await fetcher.get_search_results("artificial intelligence ethics")
    df = fetcher.parse_results(results)
    return df

# Run the async function
df = asyncio.run(search_scholar())
```

### Extracting Metadata

```python
from gtrex_scraper import MetadataService
from gtrex_scraper.fetchers.fetcher_factory import FetcherFactory
from gtrex_scraper.core.extraction_pipeline import ExtractionPipeline
from gtrex_scraper.core.enrichment_pipeline import EnrichmentPipeline
from gtrex_scraper.extractors.extractor_factory import ExtractorFactory
from gtrex_scraper.enrichers.enricher_factory import EnricherFactory

# Initialize components
fetcher_factory = FetcherFactory()
extractors = ExtractorFactory().create_extractors()
enrichers = EnricherFactory().get_all_enrichers()

# Create pipelines
extraction_pipeline = ExtractionPipeline(extractors)
enrichment_pipeline = EnrichmentPipeline(enrichers)

# Create metadata service
metadata_service = MetadataService(fetcher_factory, extraction_pipeline, enrichment_pipeline)

# Extract metadata for an article
article_info = {
    "url": "https://www.sciencedirect.com/science/article/abs/pii/S1476945X19300297",
    "domain": "sciencedirect.com"
}

# Asynchronously extract metadata
import asyncio
metadata = asyncio.run(metadata_service.extract_metadata(article_info))

# Display the metadata
print(metadata['title'])
print(metadata['abstractNote'])
print(metadata['creators'])
```

### Using Legacy Adapter

For backward compatibility with code using the old API:

```python
from gtrex_scraper.adapters.legacy_adapter import LegacyGoogleScholarScraper
import asyncio

# Initialize the legacy adapter
scraper = LegacyGoogleScholarScraper(use_proxy=True)

# Use the familiar old API with async methods
async def search_with_legacy():
    await scraper.get_search_results("artificial intelligence ethics")
    scraper.parse_search_results()
    scraper.get_zotero_metadata()
    scraper.clean_zotero_metadata()
    return await scraper.enrich_metadata()

# Run the async function
enriched_df = asyncio.run(search_with_legacy())

# Display results
print(enriched_df[['title', 'abstractNote', 'doi']])
```

## Advanced Usage

### Creating Custom Extractors

You can create custom extractors for specific domains:

```python
from gtrex_scraper.extractors.base_extractor import BaseExtractor

class MyCustomExtractor(BaseExtractor):
    def can_extract(self, content, metadata):
        # Determine if this extractor can handle the content
        return "mydomain.com" in metadata.get("domain", "")
    
    def extract(self, content, metadata):
        # Extract metadata from the content
        return {
            "title": "Extracted title",
            "abstractNote": "Extracted abstract",
            # ...other metadata fields
        }
```

### Creating Custom Enrichers

Similarly, you can create custom enrichers:

```python
from gtrex_scraper.enrichers.base_enricher import BaseEnricher

class MyCustomEnricher(BaseEnricher):
    def can_enrich(self, metadata):
        # Determine if this enricher can handle the metadata
        return "some_field" in metadata
    
    async def enrich(self, metadata):
        # Enrich the metadata
        return {
            "additional_field": "Additional value",
            # ...other metadata fields
        }
```

## Improvements Over Previous Version

The refactored GTRex Scraper offers several improvements over the previous version:

1. **Modular Architecture**: Clear separation of concerns with specialized components
2. **Extensibility**: Easy to add new fetchers, extractors, and enrichers
3. **Priority-Based Merging**: Intelligent merging of metadata from different sources
4. **Domain-Specific Extractors**: Better accuracy for specific websites
5. **Improved Error Handling**: More robust error handling and logging
6. **Backward Compatibility**: Legacy adapters for existing code
7. **Better Documentation**: Comprehensive documentation and examples
8. **Async Implementation**: Fully async implementation for better performance
9. **Proxy Rotation**: Automatic proxy rotation to avoid rate limiting

## Project Structure

```
src/gtrex_scraper/
├── __init__.py              # Package exports
├── adapters/                # Backward compatibility
│   └── legacy_adapter.py    # Legacy API adapters
├── core/                    # Core components
│   ├── extraction_pipeline.py  # Manages extractors
│   ├── enrichment_pipeline.py  # Manages enrichers
│   ├── metadata_service.py     # Main service facade
│   └── priorities.py           # Metadata source priorities
├── enrichers/               # Metadata enrichers
│   ├── base_enricher.py     # Base class for enrichers
│   ├── crossref_enricher.py # Crossref API enricher
│   ├── openalex_enricher.py # OpenAlex API enricher
│   ├── jstor_enricher.py    # JSTOR enricher
│   └── ssrn_enricher.py     # SSRN enricher
├── extractors/              # Metadata extractors
│   ├── base_extractor.py    # Base class for extractors
│   ├── metatag_extractor.py # HTML meta tag extractor
│   ├── jsonld_extractor.py  # JSON-LD extractor
│   ├── zotero_extractor.py  # Zotero translation server
│   └── domain_specific/     # Domain-specific extractors
├── fetchers/                # Content fetchers
│   ├── base_fetcher.py      # Base class for fetchers
|   ├── curl_fetcher.py      # cURL-based fetcher
│   ├── http_fetcher.py      # Basic HTTP fetcher
│   ├── playwright_fetcher.py # Browser automation
│   ├── pdf_fetcher.py       # PDF content fetcher
│   └── fallback_fetcher.py  # Multi-strategy fetcher
├── models/                  # Data models
│   └── metadata.py          # Metadata models
├── search/                  # Search functionality
│   ├── google_scholar_fetcher.py # Google Scholar
│   └── openai_parser.py     # OpenAI-based parsing
└── utils/                   # Utilities
    ├── logging_setup.py     # Logging configuration
    └── utils.py             # Common utility functions
```
