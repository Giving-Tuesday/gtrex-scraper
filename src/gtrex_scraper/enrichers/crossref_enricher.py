"""
crossref_enricher.py

Enriches metadata using the Crossref API, which provides comprehensive
academic citation metadata.
"""

import asyncio
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from gtrex_scraper.utils.utils import has_value

from .base_enricher import BaseEnricher


class CrossrefEnricher(BaseEnricher):
    """
    Enriches metadata from the Crossref API, which provides detailed
    information about academic publications based on DOIs.
    """
    def __init__(self):
        """
        Initialize the Crossref enricher.
        """
        super().__init__()
        self.base_url = "https://api.crossref.org/works"
        self.preferred_fields = {
            "date": True,
            "ISSN": True,
            "ISBN": True,
            "volume": True,
            "issue": True,
            "start_page": True,
            "end_page": True,
            "publisher": True,
        }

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

    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        Crossref enrichment requires a DOI.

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
        return [metadata["doi"]] if isinstance(metadata["doi"], str) else []

    async def _fetch_source_data(self, dois: List[str]) -> Optional[List[Dict[str, Any]]]:
        """
        Fetch data from Crossref API for the given DOIs.

        Args:
            dois: List of DOIs to fetch data for

        Returns:
            Optional[List[Dict[str, Any]]]: List of Crossref data objects or None
        """
        if not dois:
            return None

        # Create a semaphore to limit concurrent requests
        semaphore = asyncio.Semaphore(3)
        results = []

        async def fetch_with_backoff(doi: str, max_retries=5, base_delay=1):
            """Fetch with exponential backoff for rate limiting"""
            retries = 0
            while retries <= max_retries:
                try:
                    async with semaphore:
                        # Build the URL with the DOI
                        quoted_doi = quote(f"doi:{doi}")
                        url = f"{self.base_url}?filter={quoted_doi}"

                        # Make the request
                        data = await self._fetch_data(url)
                        if data and "message" in data and "items" in data["message"]:
                            return data["message"]["items"]
                        
                        return []

                except Exception as e:
                    delay = base_delay * (2**retries)
                    print(
                        f"Error fetching from Crossref: {str(e)}. Retrying after {delay} seconds..."
                    )
                    await asyncio.sleep(delay)
                    retries += 1

            print(f"Failed to fetch from Crossref after {max_retries} retries")
            return []

        # Process DOIs with delays between batches
        for i in range(0, len(dois), 10):
            batch_dois = dois[i : i + 10]

            # Add a small delay between batch creations to avoid overwhelming the API
            if i > 0:
                await asyncio.sleep(1)

            batch_results = await asyncio.gather(
                *[fetch_with_backoff(doi) for doi in batch_dois]
            )
            for batch_result in batch_results:
                results.extend(batch_result)

            # Add a delay after processing each batch
            await asyncio.sleep(2)

        return results if results else None

    def _transform_to_metadata(self, crossref_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Transform Crossref data to standard metadata format.

        Args:
            crossref_data: The Crossref data

        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
        if not crossref_data or len(crossref_data) == 0:
            return {}
            
        # Use the first result
        data = crossref_data[0]
        metadata = {}

        # Map Crossref types to standard item types
        type_crossref_to_itemType = {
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
            item_type = type_crossref_to_itemType.get(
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
