"""
crossref_enricher.py

Enriches metadata using the Crossref API, which provides comprehensive
academic citation metadata.
"""

from typing import Any
from urllib.parse import quote

from gtrex_scraper.core.priorities import PRIORITY_CROSSREF
from gtrex_scraper.utils import has_value

from .base_enricher import BaseEnricher


class CrossrefEnricher(BaseEnricher):
    """
    Enriches metadata from the Crossref API, which provides detailed
    information about academic publications based on DOIs.
    """
    PRIORITY = PRIORITY_CROSSREF
    BASE_URL = "https://api.crossref.org/works"
    MAX_BATCH_SIZE = 200
    PREFERRED_FIELDS = {
        "date": True,
        "ISSN": True,
        "ISBN": True,
        "volume": True,
        "issue": True,
        "start_page": True,
        "end_page": True,
        "publisher": True,
    }
    TYPE_CROSSREF_TO_ITEMTYPE = {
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
        Initialize the Crossref enricher.
        """
        super().__init__()

    def can_enrich(self, metadata: dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        Crossref enrichment requires a DOI.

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
        return [metadata["doi"]] if isinstance(metadata["doi"], str) else []

    def _build_api_url(self, dois: list[str]) -> str:
        """
        Build the Crossref API URL for the given DOIs.
        
        Args:
            dois: List of DOIs to include in the URL
            
        Returns:
            str: The complete URL for the API request
        """
        # Normalize DOIs
        normalized_dois = [self.normalize_doi(doi) for doi in dois]
        
        # Use different URL format based on number of DOIs
        if len(dois) > 10:
            # For larger batches, use comma-separated format
            quoted_dois = quote('doi:' + ',doi:'.join(normalized_dois))
            return f'{self.BASE_URL}?filter={quoted_dois}&rows=1000'
        else:
            # For smaller batches, use pipe-separated format
            quoted_doi = "|".join([f"doi:{doi}" for doi in normalized_dois])
            return f"{self.BASE_URL}?filter={quoted_doi}"
    
    def _parse_api_response(self, response: Any) -> list[dict[str, Any]]:
        """
        Parse the Crossref API response into a list of items.
        
        Args:
            response: The API response data
            
        Returns:
            List[Dict[str, Any]]: List of parsed items from the response
        """
        if response and "message" in response and "items" in response["message"]:
            return response["message"]["items"]
        return []
    
    def _extract_id_from_item(self, item: dict[str, Any]) -> str | None:
        """
        Extract DOI from a Crossref item.
        
        Args:
            item: Crossref data item
            
        Returns:
            Optional[str]: The extracted DOI or None
        """
        if "DOI" in item:
            return self.normalize_doi(item["DOI"])
        return None

    @staticmethod
    def _extract_identifier_types(identifiers):
        """Extract print and electronic versions of identifiers (ISSN/ISBN)"""
        if not isinstance(identifiers, list):
            return None, None

        result = {"print": None, "electronic": None}
        for entry in identifiers:
            if isinstance(entry, dict) and "type" in entry and "value" in entry:
                result[entry["type"]] = entry["value"]

        return result["print"], result["electronic"]

    def _transform_to_metadata(self, api_data: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Transform Crossref data to standard metadata format.

        Args:
            api_data: The data from the Crossref API

        Returns:
            Dict[str, Any]: The transformed metadata
        """
        if not api_data or len(api_data) == 0:
            return {}
            
        # Use the first result
        data = api_data[0]
        metadata = {}

        # Extract title
        if "title" in data and data["title"]:
            metadata["title"] = data["title"][0]

        # Extract DOI
        if "DOI" in data:
            metadata["doi"] = data["DOI"]

        # Extract URL
        if "URL" in data:
            metadata["url"] = data["URL"]

        # Extract publication type
        if "type" in data:
            item_type = self.TYPE_CROSSREF_TO_ITEMTYPE.get(
                data["type"], data["type"]
            )
            metadata["itemType"] = item_type

        # Extract abstract
        if "abstract" in data:
            metadata["abstractNote"] = data["abstract"]

        # Extract language
        if "language" in data:
            metadata["language"] = data["language"]

        # Extract publication title
        if "container-title" in data and data["container-title"]:
            container_title = data["container-title"][0]
            if metadata.get("itemType") == "bookSection":
                metadata["bookTitle"] = container_title
            elif metadata.get("itemType") == "journalArticle":
                metadata["publicationTitle"] = container_title

        # Extract volume, issue, and pages
        if "volume" in data:
            metadata["volume"] = data["volume"]
        if "issue" in data:
            metadata["issue"] = data["issue"]
        if "page" in data:
            # Split pages into start and end
            page_parts = data["page"].split("-", 1)
            if len(page_parts) > 0:
                metadata["start_page"] = page_parts[0]
            if len(page_parts) > 1:
                metadata["end_page"] = page_parts[1]

        # Extract authors
        if "author" in data:
            metadata["creators"] = [
                {
                    "firstName": author.get("given", ""),
                    "lastName": author.get("family", ""),
                    "creatorType": "author",
                }
                for author in data["author"]
                if isinstance(author, dict)
            ]

        if "issued" in data and "date-parts" in data["issued"]:
            date_parts = data["issued"]["date-parts"]
            if date_parts and date_parts[0]:
                try:
                    # Format with proper zero-padding and specificity handling
                    if len(date_parts[0]) >= 3:
                        date_str = f"{date_parts[0][0]}-{date_parts[0][1]:02d}-{date_parts[0][2]:02d}"
                    elif len(date_parts[0]) == 2:
                        date_str = f"{date_parts[0][0]}-{date_parts[0][1]:02d}"
                    elif len(date_parts[0]) == 1:
                        date_str = f"{date_parts[0][0]}"
                    else:
                        date_str = None
                        
                    if date_str:
                        # Set both fields
                        metadata["issued_date"] = date_str
                        # Also set the standard date field if not already set
                        if "date" not in metadata or not metadata["date"]:
                            metadata["date"] = date_str
                except Exception:
                    pass
        
        # Extract ISSN
        if "issn-type" in data:
            print_issn, electronic_issn = self._extract_identifier_types(data["issn-type"])
            metadata["ISSN_print"] = print_issn
            metadata["ISSN_electronic"] = electronic_issn
        elif "ISSN" in data and data["ISSN"]:
            metadata["ISSN"] = data["ISSN"][0]

        # Extract ISBN types
        if "isbn-type" in data:
            print_isbn, electronic_isbn = self._extract_identifier_types(data["isbn-type"])
            metadata["ISBN_print"] = print_isbn
            metadata["ISBN_electronic"] = electronic_isbn
        elif "ISBN" in data and data["ISBN"]:
            metadata["ISBN"] = data["ISBN"][0]
        
        # Extract publisher
        if "publisher" in data:
            metadata["publisher"] = data["publisher"]

        return metadata
