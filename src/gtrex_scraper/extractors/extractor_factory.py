"""
extractor_factory.py

Creates appropriate extractor instances for different content types.
This factory initializes and returns all available extractors to be used by the metadata pipeline.
"""

from typing import Any, Dict, List

from .adobe_digital_data_extractor import AdobeDigitalDataExtractor
from .base_extractor import BaseExtractor
from .datalayer_extractor import DataLayerExtractor
from .domain_specific import (
    AOMJournalsExtractor,
    BristolUniversityPressExtractor,
    DeGruyterExtractor,
    EmeraldExtractor,
    EbscoHostExtractor,
    FrontiersExtractor,
    GuilfordJournalsExtractor,
    HealthAffairsExtractor,
    InformitExtractor,
    MDPIExtractor,
    OUPExtractor,
    PlosExtractor,
    ProQuestExtractor,
    ResearchGateExtractor,
    SageExtractor,
    ScienceDirectExtractor,
    SpringerExtractor,
    TandfonlineExtractor,
    TaylorFrancisExtractor,
    UChicagoJournalsExtractor,
    WileyExtractor,
)
from .enhanced_abstract_extractor import EnhancedAbstractExtractor
from .jsonld_extractor import JsonLdExtractor
from .metatag_extractor import MetatagExtractor
from .zotero_extractor import ZoteroExtractor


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
        Order doesn't affect priority anymore, but keeping it organized by priority is good practice.
        """
        # Register domain-specific extractors first (highest priority)
        self.register_domain_extractor("sciencedirect.com", ScienceDirectExtractor())
        self.register_domain_extractor("tandfonline.com", TandfonlineExtractor())
        self.register_domain_extractor("link.springer.com", SpringerExtractor())
        self.register_domain_extractor("onlinelibrary.wiley.com", WileyExtractor())
        self.register_domain_extractor("frontiersin.org", FrontiersExtractor())
        self.register_domain_extractor("dx.plos.org", PlosExtractor())
        self.register_domain_extractor("journals.sagepub.com", SageExtractor())
        self.register_domain_extractor("researchgate.net", ResearchGateExtractor())
        self.register_domain_extractor("academic.oup.com", OUPExtractor())
        self.register_domain_extractor("mdpi.com", MDPIExtractor())
        self.register_domain_extractor("emerald.com", EmeraldExtractor())
        self.register_domain_extractor("taylorfrancis.com", TaylorFrancisExtractor())
        self.register_domain_extractor("guilfordjournals.com", GuilfordJournalsExtractor())
        self.register_domain_extractor("journals.uchicago.edu", UChicagoJournalsExtractor())
        self.register_domain_extractor("healthaffairs.org", HealthAffairsExtractor())
        self.register_domain_extractor("degruyter.com", DeGruyterExtractor())
        self.register_domain_extractor("journals.aom.org", AOMJournalsExtractor())
        self.register_domain_extractor("bristoluniversitypressdigital.com", BristolUniversityPressExtractor())
        self.register_domain_extractor("search.proquest.com", ProQuestExtractor())
        self.register_domain_extractor("search.informit.org", InformitExtractor())
        self.register_domain_extractor("search.ebscohost.com", EbscoHostExtractor())

        

        # Register general extractors in priority order
        self.register_extractor(ZoteroExtractor())  # Highest priority general extractor
        self.register_extractor(MetatagExtractor(collect_all=True))  # Second highest
        self.register_extractor(JsonLdExtractor())
        self.register_extractor(DataLayerExtractor())
        self.register_extractor(AdobeDigitalDataExtractor())
        self.register_extractor(EnhancedAbstractExtractor())  # Lowest priority - runs as fallback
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
    
    def get_extractors_for_content(self, content: Any, metadata: Dict[str, Any]) -> List[BaseExtractor]:
        """
        Get a list of appropriate extractors for the given content,
        prioritizing domain-specific extractors over general ones.
        
        Args:
            content: The content to extract metadata from, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            List[BaseExtractor]: List of extractors that can handle this content
        """
        extractors = []
        
        # Get URL from metadata
        url = metadata.get("url", "")
        
        # Check if we have a domain-specific extractor for this URL
        domain = self._extract_domain(url)
        if domain in self.domain_extractors:
            domain_extractor = self.domain_extractors[domain]
            if domain_extractor.can_extract(content, metadata):
                extractors.append(domain_extractor)
        
        # Add any general extractors that can handle this content
        for extractor in self.extractors:
            if extractor.can_extract(content, metadata):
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
