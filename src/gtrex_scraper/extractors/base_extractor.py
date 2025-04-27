"""
base_extractor.py

Defines an abstract base class for all extractor implementations.
An extractor is responsible for extracting metadata from content (e.g., HTML, JSON-LD, etc.).
"""

from abc import ABC, abstractmethod
from typing import Any

from gtrex_scraper.core.priorities import PRIORITY_OTHER_EXTRACTORS
from gtrex_scraper.models import ExtractorResponse, FetcherResponse


class BaseExtractor(ABC):
    """
    Abstract base class for extractors. Each extractor must implement:
      1. can_extract(url, content) -> bool
      2. extract(url, content) -> ExtractorResponse
    """
    IO_BOUND = False

    PRIORITY = PRIORITY_OTHER_EXTRACTORS

    @abstractmethod
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determines if this extractor can extract metadata from the given FetcherResponse.
        """
        pass

    @abstractmethod
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Performs the actual metadata extraction from the FetcherResponse.
        Returns a standardized ExtractorResponse object.
        """
        pass

    def get_priority(self) -> int:
        """
        Get the priority level for this extractor.
        By default, returns the class-level PRIORITY value.
        """
        return self.PRIORITY
    
    @property
    def is_io_bound(self) -> bool:
        """
        Indicates whether this extractor is IO-bound.
        IO-bound extractors make network requests or access external resources.
        """
        return self.IO_BOUND
    
    def create_response(self, metadata: dict[str, Any] = None, errors: list[str] = None, 
                    confidence: float = 1.0) -> ExtractorResponse:
        """
        Create a standardized ExtractorResponse object.
        
        Args:
            metadata: The extracted metadata, or None if extraction failed
            errors: Any errors encountered during extraction
            confidence: Confidence in the extraction (0.0-1.0)
            
        Returns:
            ExtractorResponse: A standardized response object
        """
        return ExtractorResponse(
            metadata=metadata or {},
            source=self.__class__.__name__,
            priority=self.get_priority(),
            confidence=confidence,
            errors=errors or []
        )