"""
crossref_enricher.py

Enriches metadata using the CrossRef API, which provides comprehensive
academic citation metadata.
"""

import asyncio
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import aiohttp
import pandas as pd

from gtrex_scraper.utils.utils import has_value, is_empty_or_nan

from .base_enricher import BaseEnricher


class CrossRefEnricher(BaseEnricher):
    """
    Enriches metadata from the CrossRef API, which provides detailed
    information about academic publications based on DOIs.
    """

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

    def __init__(self):
        """
        Initialize the CrossRef enricher.
        """
        self.base_url = "https://api.crossref.org/works"
        self.headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
        }
        self.enrichment_stats = {"total_enriched": 0, "fields_enriched": {}}

    def can_enrich(self, metadata: Dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        CrossRef enrichment requires a DOI.

        Args:
            metadata: The metadata to check

        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        return has_value(metadata.get("doi"))

    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Enrich metadata using the CrossRef API.

        Args:
            metadata: The metadata to enrich

        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        try:
            dois = [metadata["doi"]] if isinstance(metadata["doi"], str) else []
            if not dois:
                return None

            # Fetch data from CrossRef API
            crossref_data = await self._fetch_crossref_data(dois)
            if not crossref_data:
                return None

            # Transform CrossRef data to standard format
            crossref_metadata = self._transform_crossref_to_metadata(crossref_data[0])

            # Track statistics - compare with original metadata directly
            self._update_stats(metadata, crossref_metadata)

            # Return just the CrossRef metadata without internal merging
            # Let the EnrichmentPipeline handle priority-based merging
            return crossref_metadata
        except Exception as e:
            print(f"Error enriching metadata with CrossRef: {e}")
            return None

    async def _fetch_crossref_data(self, dois: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch data from CrossRef API for the given DOIs.

        Args:
            dois: List of DOIs to fetch data for

        Returns:
            List[Dict[str, Any]]: List of CrossRef data objects
        """
        if not dois:
            return []

        async with aiohttp.ClientSession() as session:
            # Create a semaphore to limit concurrent requests
            semaphore = asyncio.Semaphore(3)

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
                            async with session.get(
                                url, headers=self.headers
                            ) as response:
                                if response.status == 429:
                                    # If rate limited, wait and retry
                                    retry_after = int(
                                        response.headers.get("Retry-After", retries + 1)
                                    )
                                    delay = max(base_delay * (2**retries), retry_after)
                                    print(
                                        f"Rate limited by CrossRef. Retrying after {delay} seconds..."
                                    )
                                    await asyncio.sleep(delay)
                                    retries += 1
                                    continue

                                if response.status == 200:
                                    # Parse the response
                                    data = await response.json()
                                    return data["message"]["items"]

                                print(f"CrossRef API error: {response.status}")
                                return []

                    except Exception as e:
                        delay = base_delay * (2**retries)
                        print(
                            f"Error fetching from CrossRef: {str(e)}. Retrying after {delay} seconds..."
                        )
                        await asyncio.sleep(delay)
                        retries += 1

                print(f"Failed to fetch from CrossRef after {max_retries} retries")
                return []

            # Process DOIs with delays between batches
            results = []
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

            return results

    def _transform_crossref_to_metadata(
        self, crossref_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Transform CrossRef data to standard metadata format.

        Args:
            crossref_data: The CrossRef data

        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
        metadata = {}

        # Map CrossRef types to standard item types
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
        if "title" in crossref_data and crossref_data["title"]:
            metadata["title"] = crossref_data["title"][0]

        # Extract DOI
        if "DOI" in crossref_data:
            metadata["doi"] = crossref_data["DOI"]

        # Extract URL
        if "URL" in crossref_data:
            metadata["url"] = crossref_data["URL"]

        # Extract publication type
        if "type" in crossref_data:
            item_type = type_crossref_to_itemType.get(
                crossref_data["type"], crossref_data["type"]
            )
            metadata["itemType"] = item_type

        # Extract abstract
        if "abstract" in crossref_data:
            metadata["abstractNote"] = crossref_data["abstract"]

        # Extract language
        if "language" in crossref_data:
            metadata["language"] = crossref_data["language"]

        # Extract publication title
        if "container-title" in crossref_data and crossref_data["container-title"]:
            container_title = crossref_data["container-title"][0]
            if metadata.get("itemType") == "bookSection":
                metadata["bookTitle"] = container_title
            elif metadata.get("itemType") == "journalArticle":
                metadata["publicationTitle"] = container_title

        # Extract volume, issue, and pages
        if "volume" in crossref_data:
            metadata["volume"] = crossref_data["volume"]
        if "issue" in crossref_data:
            metadata["issue"] = crossref_data["issue"]
        if "page" in crossref_data:
            # Split pages into start and end
            page_parts = crossref_data["page"].split("-", 1)
            if len(page_parts) > 0:
                metadata["start_page"] = page_parts[0]
            if len(page_parts) > 1:
                metadata["end_page"] = page_parts[1]

        # Extract authors
        if "author" in crossref_data:
            metadata["creators"] = [
                {
                    "firstName": author.get("given", ""),
                    "lastName": author.get("family", ""),
                    "creatorType": "author",
                }
                for author in crossref_data["author"]
                if isinstance(author, dict)
            ]

        if "issued" in crossref_data and "date-parts" in crossref_data["issued"]:
            date_parts = crossref_data["issued"]["date-parts"]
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
        if "issn-type" in crossref_data:
            print_issn, electronic_issn = self._extract_identifier_types(crossref_data["issn-type"])
            metadata["ISSN_print"] = print_issn
            metadata["ISSN_electronic"] = electronic_issn
        elif "ISSN" in crossref_data and crossref_data["ISSN"]:
            metadata["ISSN"] = crossref_data["ISSN"][0]

        # Extract ISBN types
        if "isbn-type" in crossref_data:
            print_isbn, electronic_isbn = self._extract_identifier_types(crossref_data["isbn-type"])
            metadata["ISBN_print"] = print_isbn
            metadata["ISBN_electronic"] = electronic_isbn
        elif "ISBN" in crossref_data and crossref_data["ISBN"]:
            metadata["ISBN"] = crossref_data["ISBN"][0]
        
        # Extract publisher
        if "publisher" in crossref_data:
            metadata["publisher"] = crossref_data["publisher"]

        return metadata

    def _merge_metadata(
        self, base_metadata: Dict[str, Any], new_metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.

        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from CrossRef

        Returns:
            Dict[str, Any]: The merged metadata dictionary
        """
        merged = dict(base_metadata)  # Make a copy

        # Define which fields to prefer from CrossRef vs. the base metadata
        preferred_from_crossref = {
            "date": True,
            "ISSN": True,
            "ISBN": True,
            "volume": True,
            "issue": True,
            "start_page": True,
            "end_page": True,
            "publisher": True,
        }

        # Process each field in the new metadata
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue

            # Prefer CrossRef data for certain fields or if the base metadata field is empty
            if (
                key not in merged
                or is_empty_or_nan(merged[key])
                or preferred_from_crossref.get(key, False)
            ):
                merged[key] = value

        return merged

    def _update_stats(
        self, original_metadata: Dict[str, Any], enriched_metadata: Dict[str, Any]
    ) -> None:
        """
        Update enrichment statistics based on what was enriched.

        Args:
            original_metadata: The original metadata before enrichment
            enriched_metadata: The metadata after enrichment
        """
        enriched_fields = 0
        field_counts = {}

        # Check each field to see if it was enriched
        for key, value in enriched_metadata.items():
            if key not in original_metadata or not original_metadata[key]:
                if value:
                    enriched_fields += 1
                    field_counts[key] = field_counts.get(key, 0) + 1

        # Update the statistics
        self.enrichment_stats["total_enriched"] += enriched_fields
        for key, count in field_counts.items():
            self.enrichment_stats["fields_enriched"][key] = (
                self.enrichment_stats["fields_enriched"].get(key, 0) + count
            )
