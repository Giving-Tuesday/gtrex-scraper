"""
Enrichers Module - Metadata enrichment components for the GTRex Scraper

This module contains components that enhance metadata by querying external APIs
and services. Enrichers add additional information or improve the quality of
existing metadata fields.

Key Components:
- BaseEnricher: Abstract base class defining the enricher interface
- CrossrefEnricher: Enriches metadata using the Crossref API
- OpenAlexEnricher: Enriches metadata using the OpenAlex API
- JSTOREnricher: Enriches metadata for JSTOR articles
- SSRNEnricher: Enriches metadata for SSRN papers
- EnricherFactory: Creates and manages enricher instances
"""

from .base_enricher import BaseEnricher
from .crossref_enricher import CrossrefEnricher
from .enricher_factory import EnricherFactory
from .jstor_enricher import JSTOREnricher
from .openalex_enricher import OpenAlexEnricher
from .ssrn_enricher import SSRNEnricher

__all__ = [
    "BaseEnricher",
    "CrossrefEnricher",
    "OpenAlexEnricher",
    "JSTOREnricher",
    "SSRNEnricher",
    "EnricherFactory"
]