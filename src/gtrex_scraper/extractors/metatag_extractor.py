"""
metatag_extractor.py

Extracts metadata from HTML meta tags using a standardized mapping.
"""

import re
from datetime import datetime
from collections import defaultdict
import html
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

from .base_extractor import BaseExtractor

class MetatagExtractor(BaseExtractor):
    """
    Extracts metadata from HTML meta tags using a standardized mapping
    of metadata fields to their corresponding meta tag names.
    """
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
        defined_tags = set(tag.lower() for tags_list in MetatagExtractor.tag_map.values() for tag in tags_list)

        # Convert all meta tag names to lowercase
        meta_tags_in_soup = {
            tag["name"].lower() for tag in soup.find_all("meta") 
            if tag.has_attr("name") and tag["name"].startswith(prefixes)
        }

        undefined_tags = meta_tags_in_soup - defined_tags
        return undefined_tags
    
    # Mapping of metadata fields to their corresponding meta tag names
    tag_map = {
        "title": ["citation_title", "dc.title", "dcterms.title", "bepress_citation_title", "eprints.title", "og:title"],
        "creators": ["citation_author", "citation_authors", "dc.creator", "dcterms.creator", "eprints.creators_name", "bepress_citation_author"],
        "abstractNote": ["citation_abstract", "dcterms.abstract", "dcterms.description", "dc.description", "eprints.abstract", "og:description", "description"],
        "publicationTitle": ["citation_journal_title", "citation_book_title", "citation_conference_title", "citation_inbook_title", "dc.source", "dcterms.source", "prism.publicationName", "bepress_citation_journal_title", "eprints.publication", "citation_journal_abbrev", "prism.seriesTitle"],
        "publisher": ["citation_publisher", "dc.publisher", "dcterms.publisher", "bepress_citation_publisher"],
        "date": ["citation_date", "citation_year", "citation_online_date", "citation_publication_date", "dcterms.issued", "dc.date", "prism.publicationDate", "prism.coverDate", "prism.copyrightYear", "bepress_citation_date", "bepress_citation_online_date", "article:published_time"],
        "language": ["citation_language", "dc.language", "dcterms.language"],
        "doi": ["citation_doi", "dc.identifier", "dcterms.identifier", "prism.doi", "bepress_citation_doi", "dc.DOI", "dcterms.bibliographicCitation", "DOI"],
        "issn": ["citation_issn", "dc.identifier.issn", "prism.issn", "prism.eIssn", "bepress_citation_issn"],
        "isbn": ["citation_isbn", "dc.identifier.isbn", "prism.isbn"],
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
    
    def __init__(self, collect_all: bool = False):
        """
        Initialize the MetatagExtractor.
        
        Args:
            collect_all: If True, collect all matching values for each field
                         If False, stop at the first matching value
        """
        self.collect_all = collect_all
    
    def can_extract(self, url: str, content: Any) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content is HTML and contains meta tags.
        
        Args:
            url: The URL from which the content was fetched
            content: The content to analyze, typically HTML as a string
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content:
            return False
            
        try:
            # If content is already a BeautifulSoup object, use it directly
            if isinstance(content, BeautifulSoup):
                soup = content
            else:
                # Otherwise, parse the content as HTML
                soup = BeautifulSoup(content, 'html.parser')
                
            # Check if there are meta tags in the content
            return bool(soup.find_all('meta'))
        except Exception:
            return False

    def extract(self, url: str, content: Any) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from HTML meta tags.
        
        Args:
            url: The URL from which the content was fetched
            content: The HTML content to extract metadata from
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # If content is already a BeautifulSoup object, use it directly
            if isinstance(content, BeautifulSoup):
                soup = content
            else:
                # Otherwise, parse the content as HTML
                soup = BeautifulSoup(content, 'html.parser')
                
            meta_tags = soup.find_all('meta')
            
            # Extract metadata from meta tags
            metadata = self._extract_from_meta_tags(meta_tags)
            
            # Unescape HTML entities in text fields
            for key, value in metadata.items():
                if isinstance(value, str):
                    metadata[key] = html.unescape(value)
                elif isinstance(value, list) and key != "creators":
                    metadata[key] = [html.unescape(item) if isinstance(item, str) else item for item in value]
            
            return metadata
        except Exception as e:
            # If extraction fails, return None
            print(f"Error extracting metadata from {url}: {e}")
            return None
    
    def _extract_from_meta_tags(self, meta_tags: List) -> Dict[str, Any]:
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
                content_lookup[attr_name.lower()].append(tag["content"].strip())
        
        # Process each field in the tag map
        for field, names in self.tag_map.items():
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
                    metadata[field] = [self._parse_author(author) for author in field_values]
                elif len(set(field_values)) == 1 and field not in ["creators", "tags"]:
                    # For single values (except lists), store as scalar
                    metadata[field] = field_values[0]
                else:
                    # For multiple values or list fields, store as list
                    metadata[field] = field_values
        
        return dict(metadata)
    
    def _process_field_values(self, field: str, values: List[str]) -> List[str]:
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
        
        else:
            # For other fields, add all values
            processed_values.extend(values)
            
        return processed_values
    
    def _parse_author(self, author_str: str) -> Dict[str, str]:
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
        """
        Normalize date string to ISO 8601 format (YYYY-MM-DD).
        
        Args:
            date_str: Date string to normalize
            
        Returns:
            str: Normalized date string or original string if parsing fails
        """
        # Handle special case for YYYY/00/00 pattern
        if isinstance(date_str, str):
            year_month_day_zeros = re.match(r'(\d{4})/(\d{2})/(\d{2})', date_str)
            if year_month_day_zeros:
                year, month, day = year_month_day_zeros.groups()
                
                # If both month and day are 00, make it January 1 of that year
                if month == '00' and day == '00':
                    return f"{year}-01-01"
                
                # If only day is 00, make it the first of the given month and year
                elif day == '00' and month != '00':
                    return f"{year}-{month}-01"
        
        # Try common date formats
        date_formats = [
            '%Y-%m-%d',           # 2023-04-25
            '%Y/%m/%d',           # 2023/04/25
            '%d-%m-%Y',           # 25-04-2023
            '%d/%m/%Y',           # 25/04/2023
            '%B %d, %Y',          # April 25, 2023
            '%d %B %Y',           # 25 April 2023
            '%Y',                 # 2023 (year only)
            '%b %d, %Y',          # Apr 25, 2023
            '%d %b %Y',           # 25 Apr 2023
            '%Y-%m',              # 2023-04 (year-month)
        ]
        
        # Check if it's already in ISO format
        if re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
            return date_str
        
        # Try to parse with each format
        for fmt in date_formats:
            try:
                parsed_date = datetime.strptime(date_str, fmt)
                # Return in ISO format
                if '%Y' in fmt and '%m' not in fmt:
                    # Year only
                    return parsed_date.strftime('%Y')
                elif '%Y' in fmt and '%m' in fmt and '%d' not in fmt:
                    # Year and month only
                    return parsed_date.strftime('%Y-%m')
                else:
                    # Full date
                    return parsed_date.strftime('%Y-%m-%d')
            except ValueError:
                continue
        
        # If all parsing attempts fail, return the original string
        return date_str
