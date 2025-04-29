"""
enhanced_abstract_extractor.py

An extractor that improves abstract metadata by either:
1. Finding missing abstracts using Google Scholar descriptions as search patterns
2. Enhancing truncated abstracts found by other extractors
"""
import re

from gtrex_scraper.core.priorities import PRIORITY_ENHANCED_ABSTRACT
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import has_value, is_empty_or_nan

from ..utils import normalize, setup_logger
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
    IO_BOUND = False
    PRIORITY = PRIORITY_ENHANCED_ABSTRACT
    # Length threshold for considering an abstract potentially truncated
    TRUNCATION_THRESHOLD = 250
    
    # Markers that indicate a truncated abstract
    TRUNCATION_MARKERS = ['...', '…', '....', '. . .', '[...]']
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Can extract if either:
        1. There's a description but no abstractNote
        2. There's an abstractNote that seems truncated
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if soup is None or not fetcher_response.article_metadata:
            return False
            
        description = fetcher_response.article_metadata.get('description')
        abstract = fetcher_response.article_metadata.get('abstractNote')

        if isinstance(abstract, list):
            abstract = ' '.join(abstract)
        
        # Case 1: We have a description but no abstract
        if has_value(description) and is_empty_or_nan(abstract):
            return True
            
        # Case 2: We have an abstract that might be truncated
        if abstract and len(abstract) < self.TRUNCATION_THRESHOLD:
            # If it ends with ellipsis or truncation markers, it's likely truncated
            if any(abstract.strip().endswith(marker) for marker in self.TRUNCATION_MARKERS):
                return True
                
            # Or if it's the same as description (which is often truncated in Google Scholar)
            if has_value(description) and normalize(abstract) == normalize(description):
                return True
                
        return False
    

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract enhanced abstract metadata.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        try:
            # Get the soup object from the fetcher response
            content = fetcher_response.soup
            if not content:
                return self.create_response(errors=["No HTML content available"])
            # Initialize result
            result = {}
            
            # Try the "hail mary" approach first as a fallback
            fallback_abstract = None
            if content:
                if abstract_div := content.find(['div','p','section'],class_=re.compile("abstract", flags=re.IGNORECASE)):
                    fallback_abstract = {'abstractNote': abstract_div.get_text(strip=True)}
                    logger.info(f"Fallback abstract found using 'hail mary' approach: {len(fallback_abstract['abstractNote'])} chars")
            
            # Get search pattern text (preferably description, fallback to abstract)
            search_text = fetcher_response.article_metadata.get('description') or fetcher_response.article_metadata.get('abstractNote')
            if is_empty_or_nan(search_text):
                return self.create_response(metadata=fallback_abstract) if fallback_abstract else self.create_response(errors=["No search text available"])
                

            split_patterns = [search_text]
            for marker in self.TRUNCATION_MARKERS:
                new_patterns = []
                for text in split_patterns:
                    if marker in text:
                        new_parts = [part.strip() for part in text.split(marker) if part.strip()]
                        new_patterns.extend(new_parts)
                    else:
                        new_patterns.append(text)
                split_patterns = new_patterns

            # First attempt: Try the current approach (searching individual text nodes)
            matching_tags = []
            for clean_pattern in split_patterns:
                search_pattern = re.escape(normalize(clean_pattern))
                pattern = re.compile(f"{search_pattern}", re.IGNORECASE)
                
                # Find matching content in text nodes
                tags = content.find_all(string=lambda s, p=pattern: s and p.search(normalize(s)))
                matching_tags.extend(tags)

            # Second attempt (only if first attempt failed): Try container-based approach
            if not matching_tags:
                # Look for abstract containers specifically
                abstract_containers = content.find_all(['div', 'section'], 
                                                    class_=lambda c: c and ('abstract' in c.lower() if c else False))
                
                # Check each container's full text against our patterns
                for container in abstract_containers:
                    container_text = normalize(container.get_text())
                    for clean_pattern in split_patterns:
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
                    container_text = normalize(container.get_text())
                    matches = sum(1 for pattern in split_patterns if pattern in container_text)
                    
                    if matches > max_matches:
                        max_matches = matches
                        best_container = container
                else:
                    # Original logic for text nodes (from first attempt)
                    container = tag.parent
                    while container and (len(container.get_text()) < 1500 or len(container.name) < 3):
                        if container.name in ['div', 'section', 'article', 'abstract']:
                            # Count how many of our patterns match within this container
                            container_text = normalize(container.get_text())
                            matches = sum(1 for pattern in split_patterns if pattern in container_text)
                            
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
                    full_abstract = matching_tags[0].get_text(strip=True)
                else:
                    full_abstract = matching_tags[0].get_text(strip=True)
            else:
                # No matching content found, return fallback or error
                return self.create_response(
                    metadata=fallback_abstract,
                    errors=None if fallback_abstract else ["No matching content found"]
                )

            # Only include if it's actually longer/better than what we had
            current_abstract_len = len(fetcher_response.article_metadata.get('abstractNote', ''))
            if not fetcher_response.article_metadata.get('abstractNote') or len(full_abstract) > current_abstract_len:
                logger.info(f"Enhanced abstract found: {len(full_abstract)} chars vs original {current_abstract_len} chars")
                result['abstractNote'] = full_abstract
                return self.create_response(metadata=result)

            # If we get here, our enhanced abstract wasn't better than the original
            return self.create_response(
                metadata=fallback_abstract,
                errors=None if fallback_abstract else ["No better abstract found"]
            )
        except Exception as e:
            url = fetcher_response.article_metadata.get("url", "unknown")
            logger.error(f"Error in EnhancedAbstractExtractor for {url}: {e}")
            return self.create_response(
                metadata=fallback_abstract if fallback_abstract else None,
                errors=[f"Error extracting enhanced abstract: {str(e)}"]
            )
