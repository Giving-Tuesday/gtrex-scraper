"""
extractor_factory.py

Creates appropriate extractor instances for different content types.
This factory initializes and returns all available extractors to be used by the metadata pipeline.
"""

from typing import List, Dict, Any, Optional
from .base_extractor import BaseExtractor
from .metatag_extractor import MetatagExtractor
from .jsonld_extractor import JsonLdExtractor
from .zotero_extractor import ZoteroExtractor
from .adobe_digital_data_extractor import AdobeDigitalDataExtractor

# Import domain-specific extractors
try:
    from .domain_specific.sciencedirect_extractor import ScienceDirectExtractor
except ImportError:
    # Handle the case where the domain-specific extractor isn't available
    ScienceDirectExtractor = None

class ExtractorFactory:
    def __init__(self):
        """
        Initialize the extractor factory with empty lists for general and domain-specific extractors.
        """
        self.extractors: List[BaseExtractor] = []
        self.domain_extractors: Dict[str, BaseExtractor] = {}
        
        # Auto-register known extractors on initialization
        self._register_known_extractors()
        
    def _register_known_extractors(self):
        """
        Register the standard extractors that are always available.
        """
        # Register general extractors
        self.register_extractor(MetatagExtractor(collect_all=True))
        self.register_extractor(JsonLdExtractor())
        self.register_extractor(ZoteroExtractor())  # Register Zotero extractor
        self.register_extractor(AdobeDigitalDataExtractor())  # Register Adobe Digital Data extractor
        
        # Register domain-specific extractors
        if ScienceDirectExtractor:
            self.register_domain_extractor("sciencedirect.com", ScienceDirectExtractor())
        
    def register_extractor(self, extractor: BaseExtractor) -> None:
        """
        Register a new extractor to be used by the factory.
        
        Args:
            extractor: An instance of a class implementing BaseExtractor
        """
        self.extractors.append(extractor)
        
    def register_domain_extractor(self, domain: str, extractor: BaseExtractor) -> None:
        """
        Register a domain-specific extractor.
        
        Args:
            domain: Domain name (e.g., 'sciencedirect.com')
            extractor: A domain-specific extractor for this domain
        """
        self.domain_extractors[domain] = extractor
        
    def create_extractors(self) -> List[BaseExtractor]:
        """
        Returns all registered extractors to be used by the metadata pipeline.
        
        Returns:
            List[BaseExtractor]: List of all registered extractors
        """
        # Return a combination of all extractors
        # Domain-specific extractors will check domains in their can_extract method
        all_extractors = list(self.domain_extractors.values()) + self.extractors
        return all_extractors
    
    def get_extractors_for_content(self, url: str, content: Any) -> List[BaseExtractor]:
        """
        Get a list of appropriate extractors for the given content,
        prioritizing domain-specific extractors over general ones.
        
        Args:
            url: The URL from which the content was fetched
            content: The content to extract metadata from
            
        Returns:
            List[BaseExtractor]: List of extractors that can handle this content
        """
        extractors = []
        
        # Check if we have a domain-specific extractor for this URL
        domain = self._extract_domain(url)
        if domain in self.domain_extractors:
            domain_extractor = self.domain_extractors[domain]
            if domain_extractor.can_extract(url, content):
                extractors.append(domain_extractor)
        
        # Add any general extractors that can handle this content
        for extractor in self.extractors:
            if extractor.can_extract(url, content):
                extractors.append(extractor)
                
        return extractors
    
    def _extract_domain(self, url: str) -> str:
        """
        Extract the domain from a URL.
        
        Args:
            url: A URL string
            
        Returns:
            str: The domain name
        """
        # Import here to avoid circular imports
        from ..utils.utils import extract_domain
        return extract_domain(url)
