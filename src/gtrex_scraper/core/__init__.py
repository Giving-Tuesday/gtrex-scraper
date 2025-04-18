"""
Core Module - Central coordination components for the GTRex Scraper

This module contains the core components that orchestrate the workflow between
fetchers, extractors, and enrichers. It serves as the central coordination layer
for the metadata extraction and enrichment process.

Key Components:
- MetadataService: Main facade that coordinates the entire metadata extraction workflow
- ExtractionPipeline: Manages the sequence of extractors to process content
- EnrichmentPipeline: Manages the sequence of enrichers to enhance metadata
- Priorities: Defines priority levels for different metadata sources
"""

from .metadata_service import MetadataService
from .extraction_pipeline import ExtractionPipeline
from .enrichment_pipeline import EnrichmentPipeline
from .priorities import *

__all__ = [
    "MetadataService",
    "ExtractionPipeline", 
    "EnrichmentPipeline",
    "PRIORITY_DOMAIN_SPECIFIC",
    "PRIORITY_JSTOR_SSRN",
    "PRIORITY_ZOTERO",
    "PRIORITY_JSONLD",
    "PRIORITY_METATAG",
    "PRIORITY_ADOBE",
    "PRIORITY_OTHER_EXTRACTORS",
    "PRIORITY_OPENALEX",
    "PRIORITY_CROSSREF"
]