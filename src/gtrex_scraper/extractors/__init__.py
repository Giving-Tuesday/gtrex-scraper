"""
Extractors Module - Metadata extraction components for the GTRex Scraper

This module contains components that extract metadata from fetched content.
Each extractor specializes in a particular metadata format or source, such as
JSON-LD, metatags, or domain-specific data structures.

Key Components:
- BaseExtractor: Abstract base class defining the extractor interface
- JsonLdExtractor: Extracts metadata from JSON-LD structured data
- MetatagExtractor: Extracts metadata from HTML meta tags
- DataLayerExtractor: Extracts metadata from JavaScript data layers
- ZoteroExtractor: Extracts metadata using Zotero's translation server
- AdobeDigitalDataExtractor: Extracts metadata from Adobe's digital data object
- PDFExtractor: Extracts metadata from PDF files using AI
- GoogleScholarCacheExtractor: Extracts metadata from Google Scholar's cached version of articles
- ExtractorFactory: Creates and manages extractor instances
- Domain-specific extractors: Specialized extractors for specific publishers/platforms
  (available in the gtrex_scraper.extractors.domain_specific subpackage)
"""

from .adobe_digital_data_extractor import AdobeDigitalDataExtractor
from .base_extractor import BaseExtractor
from .datalayer_extractor import DataLayerExtractor
from .enhanced_abstract_extractor import EnhancedAbstractExtractor
from .extractor_factory import ExtractorFactory
from .google_scholar_cache_extractor import GoogleScholarCacheExtractor
from .jsonld_extractor import JsonLdExtractor
from .metatag_extractor import MetatagExtractor
from .pdf_extractor import PDFExtractor
from .zotero_extractor import ZoteroExtractor

__all__ = [
    "BaseExtractor",
    "JsonLdExtractor",
    "MetatagExtractor",
    "DataLayerExtractor",
    "ZoteroExtractor",
    "AdobeDigitalDataExtractor",
    "EnhancedAbstractExtractor",
    "PDFExtractor",
    "GoogleScholarCacheExtractor",
    "ExtractorFactory"
]
