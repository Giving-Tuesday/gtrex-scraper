"""
Defines priority levels for metadata sources.
Lower numbers indicate higher priority.
"""

# Priority levels for extractors
PRIORITY_DOMAIN_SPECIFIC = 10  # Domain-specific extractors have highest priority
PRIORITY_JSTOR_SSRN = 20       # JSTOR and SSRN enrichers (treated as domain-specific)
PRIORITY_ZOTERO = 30           # Zotero extractor (highest among general extractors)
PRIORITY_METATAG = 40          # Metatag extractor (second highest among general)
PRIORITY_JSONLD = 45           # JSON-LD extractor
PRIORITY_ADOBE = 48            # Adobe Digital Data extractor
PRIORITY_OTHER_EXTRACTORS = 50 # Other general extractors

# Priority levels for enrichers
PRIORITY_OPENALEX = 60         # OpenAlex enricher
PRIORITY_CROSSREF = 70         # CrossRef enricher (lowest priority)

__all__ = [
    "PRIORITY_DOMAIN_SPECIFIC",
    "PRIORITY_JSTOR_SSRN",
    "PRIORITY_ZOTERO",
    "PRIORITY_METATAG",
    "PRIORITY_JSONLD",
    "PRIORITY_ADOBE",
    "PRIORITY_OTHER_EXTRACTORS",
    "PRIORITY_OPENALEX",
    "PRIORITY_CROSSREF"
]