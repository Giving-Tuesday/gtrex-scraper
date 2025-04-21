"""
openalex_enricher.py

Enriches metadata using the OpenAlex API, which provides open access
to scholarly metadata.
"""

import asyncio
import html
from typing import Any, Dict, List, Optional

from gtrex_scraper.utils.utils import has_value

from .base_enricher import BaseEnricher


class OpenAlexEnricher(BaseEnricher):
    """
    Enriches metadata from the OpenAlex API, which provides detailed
    information about academic publications, particularly useful for
    getting abstracts, topic classifications, and open access links.
    """
    
    def __init__(self):
        """
        Initialize the OpenAlex enricher.
        """
        super().__init__()
        self.base_url = "https://api.openalex.org/works"
        self.contact_email = "you@example.com"
        self.preferred_fields = {
            "abstractNote": True,
            "pdf_url": True,
            "landing_page_url": True,
            "topic_domain": True,
            "field": True,
            "subfield": True,
            "topic": True,
            "score": True
        }
    
    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        OpenAlex enrichment works best with a DOI.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        return has_value(metadata.get("doi"))
    
    def _extract_identifiers(self, metadata: Dict[str, Any]) -> List[str]:
        """
        Extract DOIs from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            List[str]: List of DOIs or empty list
        """
        return [metadata['doi']] if isinstance(metadata['doi'], str) else []
    
    async def _fetch_source_data(self, dois: List[str]) -> Optional[List[Dict[str, Any]]]:
        """
        Fetch data from OpenAlex API for the given DOIs.
        
        Args:
            dois: List of DOIs to fetch data for
            
        Returns:
            Optional[List[Dict[str, Any]]]: List of OpenAlex data objects or None
        """
        if not dois:
            return None
            
        results = []
        
        # Process DOIs in batches
        for i in range(0, len(dois), 50):
            batch_dois = dois[i:i+50]
            doi_filter = "|".join(batch_dois)
            
            url = f"{self.base_url}?filter=doi:{doi_filter}&per-page=50&mailto={self.contact_email}"
            
            data = await self._fetch_data(url)
            if data and "results" in data:
                results.extend(data["results"])
            
            # Be nice to the API
            if i + 50 < len(dois):
                await asyncio.sleep(1)
        
        return results if results else None
    
    def _transform_to_metadata(self, openalex_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Transform OpenAlex data to standard metadata format.
        
        Args:
            openalex_data: The OpenAlex data
            
        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
        if not openalex_data or len(openalex_data) == 0:
            return {}
            
        # Use the first result
        data = openalex_data[0]
        metadata = {}
        
        # Map OpenAlex types to standard item types
        type_crossref_to_itemType = {
            'book-section': 'bookSection',
            'monograph': 'book',
            'report-component': 'report',
            'report': 'report',
            'peer-review': 'document',
            'book-track': 'book',
            'journal-article': 'journalArticle',
            'book-part': 'bookSection',
            'other': 'other',
            'book': 'book',
            'journal-volume': 'journalArticle',
            'book-set': 'book',
            'reference-entry': 'encyclopediaArticle',
            'proceedings-article': 'conferencePaper',
            'journal': 'journalArticle',
            'component': 'document',
            'book-chapter': 'bookSection',
            'proceedings-series': 'conferencePaper',
            'report-series': 'report',
            'proceedings': 'conferencePaper',
            'database': 'dataset',
            'standard': 'document',
            'reference-book': 'encyclopediaArticle',
            'posted-content': 'manuscript',
            'journal-issue': 'journalArticle',
            'dissertation': 'thesis',
            'grant': 'document',
            'dataset': 'dataset',
            'book-series': 'book',
            'edited-book': 'book'
        }
        
        # Extract abstract
        if "abstract_inverted_index" in data:
            metadata["abstractNote"] = self._reconstruct_text(data["abstract_inverted_index"])
        
        # Extract DOI
        if "doi" in data:
            metadata["doi"] = data["doi"].replace("https://doi.org/", "")
        
        # Extract publication type
        if "type_crossref" in data:
            metadata['itemType'] = type_crossref_to_itemType.get(data['type_crossref'], data['type_crossref'])
        
        # Extract authors
        if "authorships" in data:
            metadata["creators"] = self._extract_creators(data["authorships"])
        
        # Extract bibliographic info
        if "biblio" in data:
            biblio = data["biblio"]
            metadata["volume"] = biblio.get("volume")
            metadata["issue"] = biblio.get("issue")
            metadata["start_page"] = biblio.get("first_page")
            metadata["end_page"] = biblio.get("last_page")
        
        # Extract language
        if "language" in data:
            metadata["language"] = data["language"]
        
        # Extract publication date
        if "publication_date" in data:
            metadata["date"] = data["publication_date"]
        
        # Extract URLs
        if "best_oa_location" in data and data["best_oa_location"]:
            metadata["landing_page_url"] = data["best_oa_location"].get("landing_page_url")
            metadata["pdf_url"] = data["best_oa_location"].get("pdf_url")
        
        # Extract topic information
        if "primary_topic" in data and data["primary_topic"]:
            metadata["topic_domain"] = data["primary_topic"].get("domain", {}).get("display_name")
            metadata["field"] = data["primary_topic"].get("field", {}).get("display_name")
            metadata["subfield"] = data["primary_topic"].get("subfield", {}).get("display_name")
            metadata["topic"] = data["primary_topic"].get("display_name")
            metadata["score"] = data["primary_topic"].get("score")
        
        # Unescape HTML entities in text fields
        for key, value in metadata.items():
            if isinstance(value, str):
                metadata[key] = html.unescape(value)
        
        return metadata
    
    def _extract_creators(self, authorships: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """
        Extract creators from OpenAlex authorships data.
        
        Args:
            authorships: The authorships data from OpenAlex
            
        Returns:
            List[Dict[str, str]]: A list of creator dictionaries
        """
        creators = []
        
        for entry in authorships:
            if "author" in entry and "display_name" in entry["author"]:
                name = entry["author"]["display_name"]
                parts = name.split(" ", 1)
                creators.append({
                    "firstName": parts[0] if parts else "",
                    "lastName": parts[1] if len(parts) > 1 else "",
                    "creatorType": "author"
                })
        
        return creators
    
    def _reconstruct_text(self, word_indices):
        """
        Reconstruct text from the abstract_inverted_index format OpenAlex uses.
        
        Args:
            word_indices: Abstract inverted index from OpenAlex
            
        Returns:
            str: Reconstructed text
        """
        if not word_indices:
            return None
            
        n = max(index for positions in word_indices.values() for index in positions) + 1
        tokens = [None] * n
        
        for word, indices in word_indices.items():
            for i in indices:
                tokens[i] = word
                
        return " ".join(token or "" for token in tokens)
