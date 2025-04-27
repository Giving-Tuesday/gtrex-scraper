"""
Defines priority levels for metadata sources.
Lower numbers indicate higher priority.
"""

# Priority levels for extractors
PRIORITY_DOMAIN_SPECIFIC = 10  # Domain-specific extractors have highest priority
PRIORITY_JSONLD = 30          # JSON-LD extractor (highest among general extractors)
PRIORITY_ZOTERO = 40           # Zotero extractor
PRIORITY_METATAG = 45          # Metatag extractor 
PRIORITY_ADOBE = 48            # Adobe Digital Data extractor
PRIORITY_OTHER_EXTRACTORS = 50 # Other general extractors
PRIORITY_ENHANCED_ABSTRACT = 55 # Enhanced Abstract extractor (runs after other extractors)

# Priority levels for enrichers
PRIORITY_JSTOR = 10       # JSTOR and SSRN enrichers (treated as domain-specific)
PRIORITY_SSRN = 10       # JSTOR and SSRN enrichers (treated as domain-specific)
PRIORITY_OPENALEX = 60         # OpenAlex enricher
PRIORITY_CROSSREF = 70         # Crossref enricher (lowest priority)

__all__ = [
    "PRIORITY_DOMAIN_SPECIFIC",
    "PRIORITY_JSONLD",
    "PRIORITY_ZOTERO",
    "PRIORITY_METATAG",
    "PRIORITY_ADOBE",
    "PRIORITY_OTHER_EXTRACTORS",
    "PRIORITY_ENHANCED_ABSTRACT",
    "PRIORITY_JSTOR",
    "PRIORITY_SSRN",
    "PRIORITY_OPENALEX",
    "PRIORITY_CROSSREF"
]