"""
openalex_enricher.py

Enriches metadata using the OpenAlex API, which provides open access
to scholarly metadata.
"""

import html
from typing import Any

from gtrex_scraper.core.priorities import PRIORITY_OPENALEX
from gtrex_scraper.utils import has_value

from .base_enricher import BaseEnricher


class OpenAlexEnricher(BaseEnricher):
    """
    Enriches metadata from the OpenAlex API, which provides detailed
    information about academic publications, particularly useful for
    getting abstracts, topic classifications, and open access links.
    """
    PRIORITY = PRIORITY_OPENALEX
    BASE_URL = "https://api.openalex.org/works"
    MAX_BATCH_SIZE = 100
    CONTACT_EMAIL = "you@example.com"
    PREFERRED_FIELDS = {
        "abstractNote": True,
        "pdf_url": True,
        "landing_page_url": True,
        "topic_domain": True,
        "field": True,
        "subfield": True,
        "topic": True,
        "score": True
    }
    TYPE_OPENALEX_TO_ITEMTYPE = {
        "book-section": "bookSection",
        "monograph": "book",
        "report-component": "report",
        "report": "report",
        "peer-review": "document",
        "book-track": "book",
        "journal-article": "journalArticle",
        "book-part": "bookSection",
        "other": "other",
        "book": "book",
        "journal-volume": "journalArticle",
        "book-set": "book",
        "reference-entry": "encyclopediaArticle",
        "proceedings-article": "conferencePaper",
        "journal": "journalArticle",
        "component": "document",
        "book-chapter": "bookSection",
        "proceedings-series": "conferencePaper",
        "report-series": "report",
        "proceedings": "conferencePaper",
        "database": "dataset",
        "standard": "document",
        "reference-book": "encyclopediaArticle",
        "posted-content": "manuscript",
        "journal-issue": "journalArticle",
        "dissertation": "thesis",
        "grant": "document",
        "dataset": "dataset",
        "book-series": "book",
        "edited-book": "book",
    }
    
    def __init__(self):
        """
        Initialize the OpenAlex enricher.
        """
        super().__init__()
        
    def can_enrich(self, metadata: dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        OpenAlex enrichment works best with a DOI.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        return has_value(metadata.get("doi"))
    
    def _extract_identifiers(self, metadata: dict[str, Any]) -> list[str]:
        """
        Extract DOIs from the metadata.
        
        Args:
            metadata: The metadata to extract from
            
        Returns:
            List[str]: List of DOIs or empty list
        """
        return [metadata['doi']] if isinstance(metadata['doi'], str) else []
    
    def _build_api_url(self, dois: list[str]) -> str:
        """
        Build the OpenAlex API URL for the given DOIs.
        
        Args:
            dois: List of DOIs to include in the URL
            
        Returns:
            str: The complete URL for the API request
        """
        # Normalize DOIs
        normalized_dois = [self.normalize_doi(doi) for doi in dois]
        doi_filter = "|".join(normalized_dois)
        
        # Determine per_page parameter based on batch size
        per_page = 200 if len(dois) > 50 else 50
        
        return f"{self.BASE_URL}?filter=doi:{doi_filter}&per-page={per_page}&mailto={self.CONTACT_EMAIL}"
    
    def _parse_api_response(self, response: Any) -> list[dict[str, Any]]:
        """
        Parse the OpenAlex API response into a list of items.
        
        Args:
            response: The API response data
            
        Returns:
            List[Dict[str, Any]]: List of parsed items from the response
        """
        return response.get("results", []) if response else []
    
    def _extract_id_from_item(self, item: dict[str, Any]) -> str | None:
        """
        Extract DOI from an OpenAlex item.
        
        Args:
            item: OpenAlex data item
            
        Returns:
            Optional[str]: The extracted DOI or None
        """
        if "doi" in item:
            return self.normalize_doi(item["doi"])
        return None
    
    def _transform_to_metadata(self, api_data: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Transform OpenAlex data to standard metadata format.
        
        Args:
            api_data: The data from the OpenAlex API
            
        Returns:
            Dict[str, Any]: The transformed metadata
        """
        if not api_data or len(api_data) == 0:
            return {}
            
        # Use the first result
        data = api_data[0]
        metadata = {}
        
        # Extract abstract
        if "abstract_inverted_index" in data:
            metadata["abstractNote"] = self._reconstruct_text(data["abstract_inverted_index"])
        
        # Extract DOI
        if "doi" in data:
            metadata["doi"] = self.normalize_doi(data["doi"])
        
        # Extract publication type
        if "type_crossref" in data:
            metadata['itemType'] = self.TYPE_OPENALEX_TO_ITEMTYPE.get(data['type_crossref'], data['type_crossref'])
        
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
    
    def _extract_creators(self, authorships: list[dict[str, Any]]) -> list[dict[str, str]]:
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
