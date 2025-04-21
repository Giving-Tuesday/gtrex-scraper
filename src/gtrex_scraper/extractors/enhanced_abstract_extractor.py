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
    TRUNCATION_THRESHOLD = 250
    
    # Markers that indicate a truncated abstract
    TRUNCATION_MARKERS = ['...', '…', '....', '. . .', '[...]']
    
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

        if isinstance(abstract, list):
            abstract = ' '.join(abstract)
        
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
        try:
            # Initialize result
            result = {}
            
            # Get search pattern text (preferably description, fallback to abstract)
            search_text = metadata.get('description') or metadata.get('abstractNote')
            if not search_text:
                return None
                
            # Normalize the search text
            normalized_search = self.normalize_text(search_text)
            
            # Split by ellipsis and other truncation markers
            split_patterns = []
            for marker in self.TRUNCATION_MARKERS:
                if marker in normalized_search:
                    # Split by the marker and filter out empty strings
                    parts = [part.strip() for part in normalized_search.split(marker) if part.strip()]
                    if parts:
                        split_patterns.extend(parts)
                        break
            
            # If no splits were found, use the original text
            if not split_patterns:
                split_patterns = [normalized_search.strip()]
            
            # Remove any truncation markers from the individual patterns
            clean_patterns = []
            for pattern in split_patterns:
                clean_pattern = pattern
                for marker in self.TRUNCATION_MARKERS:
                    clean_pattern = clean_pattern.replace(marker, '')
                clean_pattern = clean_pattern.strip()
                if clean_pattern:  # Only add non-empty patterns
                    clean_patterns.append(clean_pattern)
            

            # First attempt: Try the current approach (searching individual text nodes)
            matching_tags = []
            for clean_pattern in clean_patterns:
                search_pattern = re.escape(clean_pattern)
                pattern = re.compile(f"{search_pattern}", re.IGNORECASE)
                
                # Find matching content in text nodes
                tags = content.find_all(string=lambda s: s and pattern.search(self.normalize_text(s)))
                matching_tags.extend(tags)

            # Second attempt (only if first attempt failed): Try container-based approach
            if not matching_tags:
                # Look for abstract containers specifically
                abstract_containers = content.find_all(['div', 'section'], 
                                                    class_=lambda c: c and ('abstract' in c.lower() if c else False))
                
                # Check each container's full text against our patterns
                for container in abstract_containers:
                    container_text = self.normalize_text(container.get_text())
                    for clean_pattern in clean_patterns:
                        if clean_pattern in container_text:
                            # If we find a match, create a custom Tag object to maintain compatibility
                            # with the rest of the code that expects tag objects
                            matching_tags.append(container)
                            break
            
            # Find the best container that contains the most matches
            best_container = None
            max_matches = 0

            for tag in matching_tags:
                # If the tag is already a container element (from second attempt)
                if hasattr(tag, 'name') and tag.name in ['div', 'section', 'article', 'abstract']:
                    container = tag  # Use the tag itself as the container
                    container_text = self.normalize_text(container.get_text())
                    matches = sum(1 for pattern in clean_patterns if pattern in container_text)
                    
                    if matches > max_matches:
                        max_matches = matches
                        best_container = container
                else:
                    # Original logic for text nodes (from first attempt)
                    container = tag.parent
                    while container and (len(container.get_text()) < 1500 or len(container.name) < 3):
                        if container.name in ['div', 'section', 'article', 'abstract']:
                            # Count how many of our patterns match within this container
                            container_text = self.normalize_text(container.get_text())
                            matches = sum(1 for pattern in clean_patterns if pattern in container_text)
                            
                            if matches > max_matches:
                                max_matches = matches
                                best_container = container
                            break
                        container = container.parent
            
            # Use the best container text if found, otherwise use the first matching tag
            if best_container:
                full_abstract = best_container.get_text(strip=True)
            elif matching_tags:
                # Check if the first matching tag is a string or an element
                if hasattr(matching_tags[0], 'string') and matching_tags[0].string:
                    full_abstract = matching_tags[0].string
                else:
                    full_abstract = matching_tags[0].get_text(strip=True)
            else:
                return None
            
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
        