"""
Domain-Specific Enrichers Module - Publisher-specific metadata enrichers

This module contains specialized enrichers for specific academic publishers,
platforms, and repositories. Each extractor is tailored to the unique API of a journal/publication.

These enrichers, in tandem with the domain-specific extractors, have the highest priority in the extraction pipeline as they are specifically designed for their target domains and can extract the most
accurate and complete metadata.
"""

from .jstor_enricher import JSTOREnricher
from .ssrn_enricher import SSRNEnricher

__all__ = [
    "JSTOREnricher",
    "SSRNEnricher"
]