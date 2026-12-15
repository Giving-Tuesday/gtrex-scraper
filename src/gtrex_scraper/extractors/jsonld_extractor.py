"""
Extracts metadata from JSON-LD script tags in HTML.
"""

import json
from typing import Any
from urllib.parse import unquote, urlparse

from gtrex_scraper.core.priorities import PRIORITY_JSONLD
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import find_largest_json_dict, url_host_matches

from .base_extractor import BaseExtractor, handle_extractor_exceptions


class JsonLdExtractor(BaseExtractor):
    """
    JSON-LD (JavaScript Object Notation for Linked Data) is a method of encoding
    linked data using JSON, and is often found in <script type="application/ld+json"> tags.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_JSONLD
    TYPE_MAP = {
        'ScholarlyArticle': 'journalArticle',
        'Article': 'magazineArticle',
        'TechArticle': 'report',
        'MedicalScholarlyArticle': 'journalArticle',
        'Chapter': 'bookSection',
        'Book': 'book',
        'Thesis': 'thesis',
        'Report': 'report'
    }
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the content contains JSON-LD script tags.
        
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
                
            # Check if there are JSON-LD script tags in the content
            script_tags = soup.find_all("script", type="application/ld+json")
            return bool(script_tags)
        except Exception:
            return False

    @handle_extractor_exceptions
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from JSON-LD script tags.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"NoContentError": "No HTML content available"}]
            )
            
        # Find all JSON-LD script tags
        script_tags = soup.find_all("script", type="application/ld+json")
        
        if not script_tags:
            return self.create_response(
                fetcher_response=fetcher_response,
                errors=[{"NoScriptTagsError": "No JSON-LD script tags found"}]
            )
            
        # Extract and parse JSON-LD data from all script tags
        for script in script_tags:
            if not script.string:
                continue
                
            try:
                data = json.loads(find_largest_json_dict(script.string))
                
                # Handle different JSON-LD structures
                
                # If it's a list, get the first item
                if isinstance(data, list) and data:
                    data = data[0]
                
                # If it has a mainEntity field, use that
                if isinstance(data, dict) and 'mainEntity' in data:
                    data = data['mainEntity']
                
                # If it has a @graph field, process the graph structure
                if isinstance(data, dict) and '@graph' in data and isinstance(data['@graph'], list):
                    metadata = self._process_jsonld_graph(data['@graph'])
                    if metadata:
                        return self.create_response(fetcher_response=fetcher_response, metadata=metadata)
                    
                # Only process if it's a scholarly article type
                if isinstance(data, dict) and self._is_scholarly_content(data):
                    metadata = self._transform_jsonld_to_metadata(data)
                    return self.create_response(fetcher_response=fetcher_response, metadata=metadata)
            except json.JSONDecodeError as ex:
                # Continue to next script tag if this one fails
                continue
            except Exception as ex:
                # Continue to next script tag if this one fails
                continue
        
        return self.create_response(
            fetcher_response=fetcher_response,
            errors=[{"NoValidDataError": "No valid JSON-LD data found"}]
        )
            
    def _process_jsonld_graph(self, graph: list[dict[str, Any]]) -> dict[str, Any] | None:
        """
        Process a JSON-LD @graph structure to extract metadata.
        
        Args:
            graph: The @graph array from JSON-LD data
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Build a reference map of objects by their @id
            id_map = {}
            for item in graph:
                if '@id' in item:
                    id_map[item['@id']] = item
            
            # Find the ScholarlyArticle object in the graph
            scholarly_article = None
            for item in graph:
                if self._is_scholarly_content(item):
                    scholarly_article = item
                    break
            
            if not scholarly_article:
                return None
            
            # Start with the metadata from the scholarly article
            metadata = self._transform_jsonld_to_metadata(scholarly_article)
            
            # Follow the isPartOf chain to collect additional metadata
            current = scholarly_article
            while 'isPartOf' in current:
                part_of_id = current['isPartOf']
                if part_of_id in id_map:
                    parent = id_map[part_of_id]
                    
                    # Extract metadata from parent based on its type
                    if parent.get('@type') == 'PublicationIssue':
                        if 'issueNumber' in parent and not metadata.get('issue'):
                            metadata['issue'] = parent['issueNumber']
                        if 'datePublished' in parent and not metadata.get('date'):
                            metadata['date'] = parent['datePublished']
                    
                    elif parent.get('@type') == 'PublicationVolume':
                        if 'volumeNumber' in parent and not metadata.get('volume'):
                            metadata['volume'] = parent['volumeNumber']
                    
                    elif parent.get('@type') == 'Periodical':
                        if 'name' in parent and not metadata.get('publicationTitle'):
                            metadata['publicationTitle'] = parent['name']
                        if 'issn' in parent and not metadata.get('ISSN'):
                            metadata['ISSN'] = parent['issn'][0] if isinstance(parent['issn'], list) else parent['issn']
                        if 'publisher' in parent and not metadata.get('publisher'):
                            if isinstance(parent['publisher'], dict):
                                metadata['publisher'] = parent['publisher'].get('name')
                            else:
                                metadata['publisher'] = parent['publisher']
                    
                    current = parent
                else:
                    break
            
            return metadata
        except Exception as e:
            print(f"Error processing JSON-LD graph: {e}")
            return None
    
    def _is_scholarly_content(self, data: dict[str, Any]) -> bool:
        """
        Check if the JSON-LD data represents scholarly content.
        
        Args:
            data: The JSON-LD data
            
        Returns:
            bool: True if the data represents scholarly content, False otherwise
        """
        # Check @type for common scholarly article types
        content_type = data.get('@type', '')
        if isinstance(content_type, str):
            scholarly_types = [
                'ScholarlyArticle', 'Article', 'TechArticle', 'MedicalScholarlyArticle',
                'Chapter', 'Book', 'Thesis', 'Report'
            ]
            return any(t.lower() in content_type.lower() for t in scholarly_types)
        return False
    
    def _transform_jsonld_to_metadata(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Transform JSON-LD data to metadata dictionary.
        
        Args:
            data: The JSON-LD data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Extract basic fields
        metadata['title'] = data.get('name') or data.get('headline')
        metadata['abstractNote'] = data.get('description')
        
        # Extract authors/creators
        metadata['creators'] = self._extract_creators(data.get('author', []))
        
        # Extract journal info
        if 'isPartOf' in data:
            is_part_of = data['isPartOf']
            if isinstance(is_part_of, dict):
                metadata['publicationTitle'] = is_part_of.get('name')
                metadata['volume'] = is_part_of.get('volumeNumber')
                metadata['issue'] = is_part_of.get('issueNumber')
                
                # Try to get ISSN
                if 'issn' in is_part_of:
                    metadata['ISSN'] = is_part_of['issn'][0] if isinstance(is_part_of['issn'], list) else is_part_of['issn']
        
        # Extract page info
        metadata['start_page'] = data.get('pageStart')
        metadata['end_page'] = data.get('pageEnd')
        
        # Extract date
        metadata['date'] = data.get('datePublished')
        
        # Extract DOI
        # Take the first url/sameAs entry hosted on doi.org (or dx.doi.org);
        # sameAs may be a single string or a list.
        same_as = data.get('sameAs') or []
        candidates = [data.get('url')] + (same_as if isinstance(same_as, list) else [same_as])
        for candidate in candidates:
            if url_host_matches(candidate, 'doi.org'):
                doi = unquote(urlparse(candidate).path).lstrip('/')
                if doi:
                    metadata['doi'] = doi
                    break
        
        # Extract URL
        metadata['url'] = data.get('url')
        
        # Extract language
        metadata['language'] = data.get('inLanguage', 'en')
        
        # Extract publisher
        if 'publisher' in data:
            publisher = data['publisher']
            if isinstance(publisher, dict):
                metadata['publisher'] = publisher.get('name')
            else:
                metadata['publisher'] = publisher
        
        # Extract tags/keywords
        if 'keywords' in data:
            if isinstance(data['keywords'], list):
                metadata['tags'] = data['keywords']
            elif isinstance(data['keywords'], str):
                metadata['tags'] = [kw.strip() for kw in data['keywords'].split(',')]
        
        
        # Get type and map it to itemType
        content_type = data.get('@type', 'ScholarlyArticle')
        if isinstance(content_type, str):
            for schema_type, zotero_type in self.TYPE_MAP.items():
                if schema_type.lower() in content_type.lower():
                    metadata['itemType'] = zotero_type
                    break
            if 'itemType' not in metadata:
                metadata['itemType'] = 'journalArticle'  # Default type
        
        return metadata
    
    def _extract_creators(self, authors) -> list[dict[str, str]]:
        """
        Extract creators from JSON-LD author data.
        
        Args:
            authors: The author data from JSON-LD
            
        Returns:
            List[Dict[str, str]]: A list of creator dictionaries
        """
        creators = []
        
        if not authors:
            return creators
            
        # Handle single author
        if isinstance(authors, dict):
            authors = [authors]
        
        # Handle list of authors
        if isinstance(authors, list):
            for author in authors:
                creator = {"firstName": "", "lastName": "", "creatorType": "author"}
                
                # Handle author as string or dict
                if isinstance(author, str):
                    name = author
                elif isinstance(author, dict):
                    name = author.get('name', '')
                    
                    # Check if there are already given and family names
                    if 'givenName' in author and 'familyName' in author:
                        creator['firstName'] = author['givenName']
                        creator['lastName'] = author['familyName']
                        creators.append(creator)
                        continue
                else:
                    continue
                
                # Try to parse from name string
                if name:
                    # Try "Last, First" format
                    if ',' in name:
                        parts = name.split(',', 1)
                        creator['lastName'] = parts[0].strip()
                        creator['firstName'] = parts[1].strip() if len(parts) > 1 else ""
                    # Try "First Last" format
                    else:
                        parts = name.split()
                        if len(parts) > 1:
                            creator['firstName'] = ' '.join(parts[:-1])
                            creator['lastName'] = parts[-1]
                        else:
                            creator['lastName'] = name
                
                creators.append(creator)
        
        return creators
