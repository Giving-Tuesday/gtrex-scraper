"""
Extracts metadata from HTML meta tags using a standardized mapping.
"""
import html
import re
from collections import defaultdict
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup

from gtrex_scraper.core.priorities import PRIORITY_METATAG
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import compare_text_similarity, normalize

from .base_extractor import BaseExtractor


class MetatagExtractor(BaseExtractor):
    """
    Implements extraction logic for HTML meta tags with priority-based field mapping.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_METATAG
    # Mapping of metadata fields to their corresponding meta tag names
    TAG_MAP = {
        "title": ["citation_title", "dc.title", "dcterms.title", "bepress_citation_title", "eprints.title", "og:title"],
        "creators": ["citation_author", "citation_authors", "dc.creator", "dcterms.creator", "eprints.creators_name", "bepress_citation_author"],
        "abstractNote": ["citation_abstract", "dcterms.abstract", "dcterms.description", "dc.description", "eprints.abstract", "og:description", "description"],
        "publicationTitle": ["citation_journal_title", "citation_book_title", "citation_conference_title", "citation_inbook_title", "dc.source", "dcterms.source", "prism.publicationName", "bepress_citation_journal_title", "eprints.publication", "citation_journal_abbrev", "prism.seriesTitle"],
        "publisher": ["citation_publisher", "dc.publisher", "dcterms.publisher", "bepress_citation_publisher"],
        "date": ["citation_date", "citation_year", "citation_online_date", "citation_publication_date", "dcterms.issued", "dc.date", "prism.publicationDate", "prism.coverDate", "prism.copyrightYear", "bepress_citation_date", "bepress_citation_online_date", "article:published_time"],
        "language": ["citation_language", "dc.language", "dcterms.language"],
        "doi": ["citation_doi", "dc.identifier", "dcterms.identifier", "prism.doi", "bepress_citation_doi", "dc.DOI", "dcterms.bibliographicCitation", "DOI"],
        "ISSN": ["citation_issn", "dc.identifier.issn", "prism.issn", "prism.eIssn", "bepress_citation_issn", "citation_eIssn"],
        "ISBN": ["citation_isbn", "dc.identifier.isbn", "prism.isbn"],
        "volume": ["citation_volume", "prism.volume", "prism.seriesNumber", "eprints.volume", "bepress_citation_volume"],
        "issue": ["citation_issue", "prism.number", "prism.issueIdentifier", "eprints.number", "bepress_citation_issue"],
        "pages": ["eprints.pagerange", "prism.pageRange"],
        "start_page": ["citation_firstpage", "prism.startingPage", "eprints.firstpage", "bepress_citation_firstpage", "citation_first_page"],
        "end_page": ["citation_lastpage", "citation_last_page", "prism.endingPage", "eprints.lastpage", "bepress_citation_lastpage", "citation_last_page"],
        "itemType": ["citation_dissertation_name", "dc.type", "citation_article_type",  "dcterms.type", "prism.genre", "prism.contentType", "prism.aggregationType", "eprints.type", "og:type"],
        "tags": ["citation_keywords", "dc.subject", "dcterms.subject", "prism.keyword", "prism.academicField", "keywords", "article:tag"],
        "url": ["citation_public_url", "citation_fulltext_html_url", "citation_abstract_html_url", "prism.url", "bepress_citation_abstract_html_url", "eprints.official_url", "og:url"],
        "pdf_url": ["citation_pdf_url", "citation_pdf_url", "citation_abstract_pdf_url", "bepress_citation_pdf_url"],
    }
    
    @staticmethod
    def _deduplicate_by_substring(values: list[str], keep_longest: bool = True) -> list[str]:
        """
        Deduplicate a list of strings by removing values that are substrings of other values.
        Uses normalized strings for comparison but returns original strings.
        
        Args:
            values: List of strings to deduplicate
            keep_longest: If True, keep the longest strings when one is a substring of another
                        If False, keep the shortest strings
        
        Returns:
            List[str]: Deduplicated list of strings
        """
        if not values or len(values) <= 1:
            return values
            
        # Create a mapping of original strings to their normalized versions
        original_to_normalized = {s: normalize(s) for s in values}
        
        # Sort by length of normalized string
        sorted_values = sorted(values, key=lambda s: len(original_to_normalized[s]), reverse=keep_longest)
        
        to_keep = []
        for i, s in enumerate(sorted_values):
            normalized_s = original_to_normalized[s]
            if any(normalized_s in original_to_normalized[longer] for longer in sorted_values[:i]):
                continue
            to_keep.append(s)
        
        return to_keep
    
    @staticmethod
    def _deduplicate_by_similarity(values: list[str], threshold: float = 0.9, keep_longest: bool = True) -> list[str]:
        """
        Deduplicate a list of strings by removing values that are similar based on Levenshtein ratio.
        
        Args:
            values: List of strings to deduplicate
            threshold: Similarity threshold (0.0 to 1.0) above which strings are considered duplicates
            keep_longest: If True, keep the longest string when duplicates are found
        
        Returns:
            List[str]: Deduplicated list of strings
        """
        if not values or len(values) <= 1:
            return values
            
        # Create a mapping of original strings to their normalized versions
        original_to_normalized = {s: normalize(s) for s in values}
        
        # Sort by length of normalized string (longest first if keep_longest is True)
        sorted_values = sorted(values, key=lambda s: len(original_to_normalized[s]), reverse=keep_longest)
        
        to_keep = []
        for _, current in enumerate(sorted_values):
            normalized_current = original_to_normalized[current]
            
            # Check if current string is similar to any string we've already decided to keep
            is_duplicate = False
            for kept in to_keep:
                normalized_kept = original_to_normalized[kept]
                
                # First check substring containment (fast check)
                if normalized_current in normalized_kept or normalized_kept in normalized_current:
                    is_duplicate = True
                    break
                    
                # If not a substring, check Levenshtein similarity
                similarity = compare_text_similarity(normalized_current,normalized_kept)['levenshtein']
                if similarity >= threshold:
                    is_duplicate = True
                    break
            
            if not is_duplicate:
                to_keep.append(current)
        
        return to_keep
    @staticmethod
    def get_undefined_meta_tags(soup: BeautifulSoup) -> set:
        """
        Find meta tags in the soup that are not defined in the tag_map.
        
        Args:
            soup: BeautifulSoup object containing HTML
            
        Returns:
            set: Set of undefined meta tag names
        """
        prefixes = ("dc.", "dcterms.", "citation_", "og:", "eprints.", "prism.", "bepress_")
        
        # Convert all defined tags to lowercase
        defined_tags = set(tag.lower() for tags_list in MetatagExtractor.TAG_MAP.values() for tag in tags_list)

        # Convert all meta tag names to lowercase
        meta_tags_in_soup = {
            tag["name"].lower() for tag in soup.find_all("meta") 
            if tag.has_attr("name") and tag["name"].startswith(prefixes)
        }

        undefined_tags = meta_tags_in_soup - defined_tags
        return undefined_tags
    
    def __init__(self, collect_all: bool = False):
        """
        Initialize the MetatagExtractor.
        
        Args:
            collect_all: If True, collect all matching values for each field
                         If False, stop at the first matching value
        """
        self.collect_all = collect_all
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content is HTML and contains meta tags.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        try:
                
            # Check if there are meta tags in the content
            return bool(soup.find_all('meta'))
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from HTML meta tags.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        try:
            # Get the soup object from the fetcher response
            soup = fetcher_response.soup
            if not soup:
                return self.create_response(errors=["No HTML content available"])
                
            meta_tags = soup.find_all('meta')
            
            # Extract metadata from meta tags
            metadata = self._extract_from_meta_tags(meta_tags)
            
            for key, value in metadata.items():
                if isinstance(value, str):
                    metadata[key] = html.unescape(value)
                elif isinstance(value, list) and key != "creators":
                    deduplicated = list(set([html.unescape(item) if isinstance(item, str) else item for item in value]))
                    # For fields that shouldn't be lists (except tags), check for substring containment
                    if key not in ["tags"] and len(deduplicated) > 1:
                        deduplicated = self._deduplicate_by_substring(deduplicated)
                        deduplicated = self._deduplicate_by_similarity(deduplicated)
                            
                    metadata[key] = deduplicated[0] if len(deduplicated) == 1 else deduplicated
            
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from {url}: {str(e)}"]
            )
    
    def _extract_from_meta_tags(self, meta_tags: list) -> dict[str, Any]:
        """
        Extract metadata from meta tags.
        
        Args:
            meta_tags: List of BeautifulSoup meta tag elements
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = defaultdict(list)
        content_lookup = defaultdict(list)
        
        # Build a lookup table of meta tag names to their content
        for tag in meta_tags:
            # Check both 'name' and 'property' attributes
            name = tag.get("name", "")
            property_attr = tag.get("property", "")
            attr_name = name or property_attr
            
            if attr_name and tag.has_attr("content"):
                content = re.sub(r'<.*?>', '', tag["content"].strip().removesuffix('...').removesuffix('…'))
                content_lookup[attr_name.lower()].append(content)
        
        # Process each field in the tag map
        for field, names in self.TAG_MAP.items():
            non_og_values = []  # To store non-og tag values
            og_values = []      # To store og tag values
            found_non_og = False
            
            # Process all tags for this field
            for name in names:
                name = name.lower()
                if name in content_lookup:
                    values = content_lookup[name]
                    
                    # Special handling for pages field
                    if field == "pages" and name in ["eprints.pagerange", "prism.pagerange"]:
                        # Handle pages specially
                        start = content_lookup.get("citation_firstpage", content_lookup.get("prism.startingpage", []))
                        end = content_lookup.get("citation_lastpage", content_lookup.get("prism.endingpage", []))
                        if start and end:
                            page_value = f"{start[0]}-{end[0]}"
                        elif start:
                            page_value = start[0]
                        elif end:
                            page_value = end[0]
                        else:
                            # If no specific page fields, process values normally
                            if name.startswith("og:"):
                                og_values.extend(values)
                            else:
                                non_og_values.extend(values)
                            continue
                        
                        # Add the page value to the appropriate list
                        if name.startswith("og:"):
                            og_values.append(page_value)
                        else:
                            non_og_values.append(page_value)
                    else:
                        # Process values based on field type
                        processed_values = self._process_field_values(field, values)
                        
                        # Add to either og_values or non_og_values
                        if name.startswith("og:"):
                            og_values.extend(processed_values)
                        else:
                            non_og_values.extend(processed_values)
                            found_non_og = True
                    
                    # If not collecting all values and we found non-og values, stop looking at og values
                    if not self.collect_all and found_non_og and name.startswith("og:"):
                        break
                    
                    # If not collecting all values and we have values, stop
                    if not self.collect_all and ((non_og_values and not name.startswith("og:")) or (og_values and not found_non_og)):
                        break
            
            # Prioritize non-og values over og values
            field_values = non_og_values if non_og_values else og_values
            
            # Add the collected values to metadata
            if field_values:
                if field == "creators":
                    # Parse author names into structured format
                    metadata[field] = list({tuple(c.items()): c for c in [self._parse_author(author) for author in field_values]}.values())
                elif len(set(field_values)) == 1 and field not in ["creators", "tags"]:
                    # For single values (except lists), store as scalar
                    metadata[field] = field_values[0]
                else:
                    # For multiple values or list fields, store as list
                    metadata[field] = field_values
        
        return dict(metadata)
    
    def _process_field_values(self, field: str, values: list[str]) -> list[str]:
        """
        Process values based on field type.
        
        Args:
            field: The metadata field name
            values: List of values to process
            
        Returns:
            List[str]: Processed values
        """
        processed_values = []
        
        if field in ["creators", "tags"]:
            for val in values:
                # Use different separators based on field type
                separators = [';'] if field == "creators" else [';', ',']
                
                # Try each separator
                for separator in separators:
                    if separator in val:
                        processed_values.extend([v.strip() for v in val.split(separator) if v.strip()])
                        break
                else:
                    # No separator found, add as is
                    processed_values.append(val.strip())
        
        elif field == "date":
            # Normalize date format
            processed_values.extend([self._normalize_date(val) for val in values])
        
        elif field == "doi":
            # First normalize the DOIs (remove prefix, replace underscores)
            normalized_dois = [
                val.replace("doi:", "").replace("_", "/") if val.startswith("doi:") else val.replace("_", "/")
                for val in values
            ]
            # Then filter to only include DOIs that match the standard format (10.xxxx)
            processed_values.extend([
                doi for doi in normalized_dois if re.search(r'10\.\d{4}', doi)
            ])
        else:
            # For other fields, add all values
            processed_values.extend(values)
            
        return processed_values
    
    def _parse_author(self, author_str: str) -> dict[str, str]:
        """
        Parse author string into structured format.
        
        Args:
            author_str: Author string to parse
            
        Returns:
            Dict[str, str]: Author information in format {'firstName': '', 'lastName': '', 'creatorType': 'author'}
        """
        author_info = {'firstName': '', 'lastName': '', 'creatorType': 'author'}
        
        # Try to extract first and last name
        # Format: "Last, First"
        if ',' in author_str:
            parts = author_str.split(',', 1)
            author_info['lastName'] = parts[0].strip()
            author_info['firstName'] = parts[1].strip() if len(parts) > 1 else ''
        # Format: "First Last"
        else:
            parts = author_str.split()
            if len(parts) > 1:
                author_info['firstName'] = ' '.join(parts[:-1])
                author_info['lastName'] = parts[-1]
            else:
                author_info['lastName'] = author_str
        
        return author_info
    
    def _normalize_date(self, date_str: str) -> str:
        ts = pd.to_datetime(date_str, errors="coerce", format="mixed", utc=True)
        iso = ts.strftime("%Y-%m-%d") if pd.notna(ts) else None
        if iso:
            return iso
        else:
            return date_str
