"""
Enrichers Module - Metadata enrichment components for the GTRex Scraper

This module contains components that enhance metadata by querying external APIs
and services. Enrichers add additional information or improve the quality of
existing metadata fields.

Key Components:
- BaseEnricher: Abstract base class defining the enricher interface
- CrossrefEnricher: Enriches metadata using the Crossref API
- OpenAlexEnricher: Enriches metadata using the OpenAlex API
- EnricherFactory: Creates and manages enricher instances
- Domain-specific enrichers: Specialized enrichers for specific publishers/platforms
  (available in the gtrex_scraper.enrichers.domain_specific subpackage)
"""

from .base_enricher import BaseEnricher
from .crossref_enricher import CrossrefEnricher
from .enricher_factory import EnricherFactory
from .openalex_enricher import OpenAlexEnricher

__all__ = [
    "BaseEnricher",
    "CrossrefEnricher",
    "OpenAlexEnricher",
    "EnricherFactory"
]