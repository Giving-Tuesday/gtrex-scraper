"""
enhanced_abstract_extractor.py

An extractor that improves abstract metadata by either:
1. Finding missing abstracts using Google Scholar descriptions as search patterns
2. Enhancing truncated abstracts found by other extractors
"""

import re
import unicodedata
from typing import Any, Dict, Optional

from ..utils.logging_setup import setup_logger
from .base_extractor import BaseExtractor

logger = setup_logger(name=__name__)

class EnhancedAbstractExtractor(BaseExtractor):
    """
    An extractor that improves abstract metadata by either:
    1. Finding missing abstracts using Google Scholar descriptions as search patterns
    2. Enhancing truncated abstracts found by other extractors
    
    This extractor should typically run late in the pipeline to enhance
    results from other extractors.
    """
    
    # Length threshold for considering an abstract potentially truncated
    TRUNCATION_THRESHOLD = 200
    
    # Markers that indicate a truncated abstract
    TRUNCATION_MARKERS = ['...', '…', '....', '. . .', '[...]', 'etc']
    
    @staticmethod
    def normalize_text(text):
        """
        Normalize text by removing extra whitespace and standardizing characters.
        
        Args:
            text: The text to normalize
            
        Returns:
            str: Normalized text
        """
        if not text:
            return ""
        return ' '.join(unicodedata.normalize('NFKC', str(text)).split())
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Can extract if either:
        1. There's a description but no abstractNote
        2. There's an abstractNote that seems truncated
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'description' and 'abstractNote'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if content is None or not metadata:
            return False
            
        description = metadata.get('description')
        abstract = metadata.get('abstractNote')
        
        # Case 1: We have a description but no abstract
        if description and not abstract:
            return True
            
        # Case 2: We have an abstract that might be truncated
        if abstract and len(abstract) < self.TRUNCATION_THRESHOLD:
            # If it ends with ellipsis or truncation markers, it's likely truncated
            if any(abstract.strip().endswith(marker) for marker in self.TRUNCATION_MARKERS):
                return True
                
            # Or if it's the same as description (which is often truncated in Google Scholar)
            if description and self.normalize_text(abstract) == self.normalize_text(description):
                return True
                
        return False
    
    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract or enhance abstractNote by finding content matching patterns.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'description' and 'abstractNote'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Initialize result
            result = {}
            
            # Get search pattern text (preferably description, fallback to abstract)
            search_text = metadata.get('description') or metadata.get('abstractNote')
            if not search_text:
                return None
                
            # Normalize and build search pattern
            normalized_search = self.normalize_text(search_text)
            
            # Escape for regex, but handle ellipsis/truncation specially
            clean_search = normalized_search
            for marker in self.TRUNCATION_MARKERS:
                clean_search = clean_search.rstrip(marker)
            clean_search = clean_search.rstrip()  # Remove any trailing spaces
            
            search_pattern = re.escape(clean_search)
            pattern = re.compile(f"{search_pattern}", re.IGNORECASE)
            
            # Find matching content
            tag = content.find(string=lambda s: s and pattern.search(self.normalize_text(s)))
            
            if not tag:
                return None
                
            # Get a good container for better context
            container = tag.parent
            while container and (len(container.get_text()) < 1500 or len(container.name) < 3):
                if container.name in ['p', 'div', 'section', 'article', 'abstract']:
                    break
                container = container.parent
                
            # Use the container text if found, otherwise just the tag text
            full_abstract = container.get_text(strip=True) if container else tag.string
            
            # Only include if it's actually longer/better than what we had
            current_abstract_len = len(metadata.get('abstractNote', ''))
            if not metadata.get('abstractNote') or len(full_abstract) > current_abstract_len:
                logger.info(f"Enhanced abstract found: {len(full_abstract)} chars vs original {current_abstract_len} chars")
                result['abstractNote'] = full_abstract
                return result
                
            return None
                
        except Exception as e:
            url = metadata.get("url", "unknown")
            logger.error(f"Error in EnhancedAbstractExtractor for {url}: {e}")
            return None
