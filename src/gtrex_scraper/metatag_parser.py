from bs4 import BeautifulSoup
from collections import defaultdict
from datetime import datetime
import re

def normalize_date(date_str):
    """
    Normalize date string to ISO 8601 format (YYYY-MM-DD).
    Handles various common date formats.
    
    Args:
        date_str (str): Date string to normalize
        
    Returns:
        str: Normalized date string in ISO 8601 format, or original string if parsing fails
    """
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

def parse_author(author_str):
    """
    Parse author string into structured format.
    Handles various author name formats.
    
    Args:
        author_str (str): Author string to parse
        
    Returns:
        dict: Parsed author information in format {'firstName': '', 'lastName': '', 'creatorType': 'author'}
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

def meta_tag_extractor(html, collect_all=False):
    """
    Extract metadata from HTML meta tags.
    
    Args:
        html (str): HTML content to extract metadata from
        collect_all (bool): If True, collect all matching values for each field
                           If False, stop at the first matching value
    
    Returns:
        dict: Extracted metadata
    """
    soup = BeautifulSoup(html, 'html.parser')
    meta_tags = soup.find_all('meta')

    tag_map = {
        "title": ["citation_title", "dc.title", "dcterms.title", "bepress_citation_title", "eprints.title", "og:title"],
        "creators": ["citation_author", "citation_authors", "dc.creator", "dcterms.creator", "eprints.creators_name", "bepress_citation_author"],
        # "author_institution": ["citation_author_institution", "bepress_citation_author_institution", "prism.organization"],
        # "author_info": ["citation_author_email", "citation_author_orcid"],
        "abstract": ["citation_abstract", "dcterms.abstract", "dcterms.description", "dc.description", "eprints.abstract", "og:description", "description"],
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
        "itemType": ["citation_dissertation_name", "dc.type", "dcterms.type", "prism.genre", "prism.contentType", "prism.aggregationType", "eprints.type", "og:type"],
        "tags": ["citation_keywords", "dc.subject", "dcterms.subject", "prism.keyword", "prism.academicField", "keywords", "article:tag"],
        "url": ["citation_public_url", "citation_fulltext_html_url", "citation_abstract_html_url", "citation_abstract_pdf_url", "prism.url", "bepress_citation_pdf_url", "bepress_citation_abstract_html_url", "eprints.official_url", "og:url"],
        # "section": ["citation_section", "prism.section", "prism.issueName", "article:section"],
        # "rights": ["dc.rights", "pur.copyright"],
        # "format": ["dc.format", "dcterms.format", "dcterms.medium", "dcterms.extent"],
        # "citation": ["eprints.citation", "citation_reference"],
        # "identifiers": ["citation_pmid", "citation_mjid", "citation_id", "citation_id_from_sass_path", "eprints.id_number"],
        # "status": ["eprints.ispublished"],
        # "edition": ["prism.bookEdition"]
    }

    metadata = defaultdict(list)

    content_lookup = defaultdict(list)
    for tag in meta_tags:
        # Check both 'name' and 'property' attributes
        name = tag.get("name", "")
        property_attr = tag.get("property", "")
        attr_name = name or property_attr
        
        if attr_name and tag.has_attr("content"):
            content_lookup[attr_name.lower()].append(tag["content"].strip())

    def process_field_values(field, values):
        """Helper function to process values based on field type"""
        processed_values = []
        
        if field in ["creators", "tags", "keywords"]:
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
        
        elif field == "author_info":
            # Store author info as is
            processed_values.extend(values)
        
        elif field == "date":
            # Normalize date format
            processed_values.extend([normalize_date(val) for val in values])
        
        else:
            # For other fields, add all values
            processed_values.extend(values)
            
        return processed_values
    
    for field, names in tag_map.items():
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
                    # Process values based on whether it's an og tag or not
                    if name.startswith("og:"):
                        og_values.extend(process_field_values(field, values))
                    else:
                        non_og_values.extend(process_field_values(field, values))
                        found_non_og = True
                
                # If not collecting all values and we found non-og values, we can stop looking at og values
                if not collect_all and found_non_og and name.startswith("og:"):
                    break
                
                # If not collecting all values and we have values (either og or non-og), we can stop
                if not collect_all and ((non_og_values and not name.startswith("og:")) or (og_values and not found_non_og)):
                    break
        
        # Prioritize non-og values over og values
        field_values = non_og_values if non_og_values else og_values
        
        # Add the collected values to metadata
        if field_values:
            if field == "creators":
                # Parse author names into structured format
                metadata[field] = [parse_author(author) for author in field_values]
            elif len(field_values) == 1 and field not in ["creators", "tags", "keywords"]:
                # For single values (except lists), store as scalar
                metadata[field] = field_values[0]
            else:
                # For multiple values, store as list
                metadata[field] = field_values

    return dict(metadata)
