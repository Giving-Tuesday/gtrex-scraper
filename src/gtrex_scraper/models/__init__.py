"""
Models Module - Data structures for the GTRex Scraper

This module defines the data structures used throughout the GTRex Scraper.
It includes Pydantic models for validation, serialization, and deserialization
of metadata.

Key Components:
- FetcherResponse: Standardized response format among Fetchers
- ExtractorResponse: Standardized response format for extractors
- EnricherResponse: Standardized response format for enrichers
- MergedMetadataResponse: Merged response format for metadata
- MetadataContribution: Represents a contribution to metadata from either an extractor or enricher
- METADATA_EXTRACTION_SCHEMA: JSON schema used for OpenAI's structured outputs API
"""

from .metadata import MetadataExtraction
from .response import (
    EnricherResponse,
    ExtractorResponse,
    FetcherResponse,
    MergedMetadataResponse,
    MetadataContribution,
)
from .schemas import METADATA_EXTRACTION_SCHEMA

__all__ = [
    "MetadataExtraction",
    "MetadataContribution",
    "FetcherResponse",
    "Creator",
    "ExtractorResponse",
    "MergedMetadataResponse",
    "EnricherResponse",
    "METADATA_EXTRACTION_SCHEMA"
]
