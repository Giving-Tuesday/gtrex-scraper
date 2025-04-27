"""
Core Module - Central coordination components for the GTRex Scraper

This module contains the core components that orchestrate the workflow between
fetchers, extractors, and enrichers. It serves as the central coordination layer
for the metadata extraction and enrichment process.

Key Components:
- MetadataService: Main facade that coordinates the entire metadata extraction workflow
- FetcherPipeline: Manages the sequence of fetchers to retrieve content
- ExtractionPipeline: Manages the sequence of extractors to process content
- EnrichmentPipeline: Manages the sequence of enrichers to enhance metadata
- Priorities: Defines priority levels for different metadata sources
"""

from .enrichment_pipeline import EnrichmentPipeline
from .extraction_pipeline import ExtractionPipeline
from .fetcher_pipeline import FetcherPipeline
from .metadata_service import MetadataService
from .priorities import (
    PRIORITY_ADOBE,
    PRIORITY_CROSSREF,
    PRIORITY_DOMAIN_SPECIFIC,
    PRIORITY_ENHANCED_ABSTRACT,
    PRIORITY_JSONLD,
    PRIORITY_JSTOR,
    PRIORITY_METATAG,
    PRIORITY_OPENALEX,
    PRIORITY_OTHER_EXTRACTORS,
    PRIORITY_SSRN,
    PRIORITY_ZOTERO,
)

__all__ = [
    "MetadataService",
    "FetcherPipeline",
    "ExtractionPipeline",
    "EnrichmentPipeline",
    "PRIORITY_DOMAIN_SPECIFIC",
    "PRIORITY_JSTOR",
    "PRIORITY_SSRN",
    "PRIORITY_ZOTERO",
    "PRIORITY_JSONLD",
    "PRIORITY_METATAG",
    "PRIORITY_ADOBE",
    "PRIORITY_ENHANCED_ABSTRACT",
    "PRIORITY_OTHER_EXTRACTORS",
    "PRIORITY_OPENALEX",
    "PRIORITY_CROSSREF"
]