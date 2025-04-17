"""
base_extractor.py

Defines an abstract base class for all extractor implementations.
An extractor is responsible for extracting metadata from content (e.g., HTML, JSON-LD, etc.).
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class BaseExtractor(ABC):
    """
    Abstract base class for extractors. Each extractor must implement:
      1. can_extract(url, content) -> bool
      2. extract(url, content) -> dict
    """
    
    @abstractmethod
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this extractor can extract metadata from the given content.
        For example, a JSON-LD extractor might check if the content contains
        JSON-LD script tags.
        
        Args:
            content: The content to analyze, typically HTML as a string or BeautifulSoup object.
            metadata: The metadata dictionary containing information such as 'url' and 'domain'.
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise.
        """
        pass

    @abstractmethod
    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Performs the actual metadata extraction from the content. Returns a dictionary
        containing the extracted metadata or None if extraction fails.
        
        Args:
            content: The content to extract metadata from.
            metadata: The metadata dictionary containing information such as 'url' and 'domain'.
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None.
        """
        pass
