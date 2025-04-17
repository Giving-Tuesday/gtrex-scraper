"""
openalex_enricher.py

Enriches metadata using the OpenAlex API, which provides open access
to scholarly metadata.
"""

import asyncio
import aiohttp
import html
import pandas as pd
from typing import Dict, Any, List, Optional

from gtrex_scraper.utils.utils import has_value, is_empty_or_nan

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
        self.base_url = "https://api.openalex.org/works"
        self.contact_email = "you@example.com"  # Replace with a real email
        self.enrichment_stats = {
            'total_enriched': 0,
            'fields_enriched': {}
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
    
    async def enrich(self, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Enrich metadata using the OpenAlex API.
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing enriched metadata fields or None
        """
        try:
            dois = [metadata['doi']] if isinstance(metadata['doi'], str) else []
            if not dois:
                return None
                
            # Fetch data from OpenAlex API
            openalex_data = await self._fetch_openalex_data(dois)
            if not openalex_data:
                return None
                
            # Transform OpenAlex data to standard format
            openalex_metadata = self._transform_openalex_to_metadata(openalex_data[0])
            
            # Track statistics - compare with original metadata directly
            self._update_stats(metadata, openalex_metadata)
            
            # Return just the OpenAlex metadata without internal merging
            # Let the EnrichmentPipeline handle priority-based merging
            return openalex_metadata
        except Exception as e:
            print(f"Error enriching metadata with OpenAlex: {e}")
            return None
    
    async def _fetch_openalex_data(self, dois: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch data from OpenAlex API for the given DOIs.
        
        Args:
            dois: List of DOIs to fetch data for
            
        Returns:
            List[Dict[str, Any]]: List of OpenAlex data objects
        """
        if not dois:
            return []
            
        async with aiohttp.ClientSession() as session:
            results = []
            
            # Process DOIs in batches
            for i in range(0, len(dois), 50):
                batch_dois = dois[i:i+50]
                doi_filter = "|".join(batch_dois)
                
                url = f"{self.base_url}?filter=doi:{doi_filter}&per-page=50&mailto={self.contact_email}"
                
                try:
                    async with session.get(url) as response:
                        if response.status == 200:
                            data = await response.json()
                            if "results" in data:
                                results.extend(data["results"])
                        else:
                            print(f"OpenAlex API error: {response.status}")
                except Exception as e:
                    print(f"Error fetching from OpenAlex: {e}")
                
                # Be nice to the API
                if i + 50 < len(dois):
                    await asyncio.sleep(1)
            
            return results
    
    def _transform_openalex_to_metadata(self, openalex_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform OpenAlex data to standard metadata format.
        
        Args:
            openalex_data: The OpenAlex data
            
        Returns:
            Dict[str, Any]: A dictionary containing transformed metadata fields
        """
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
        if "abstract_inverted_index" in openalex_data:
            metadata["abstractNote"] = self._reconstruct_text(openalex_data["abstract_inverted_index"])
        
        # Extract DOI
        if "doi" in openalex_data:
            metadata["doi"] = openalex_data["doi"].replace("https://doi.org/", "")
        
        # Extract publication type
        if "type_crossref" in openalex_data:
            metadata['itemType'] = type_crossref_to_itemType.get(openalex_data['type_crossref'], openalex_data['type_crossref'])
        
        # Extract authors
        if "authorships" in openalex_data:
            metadata["creators"] = self._extract_creators(openalex_data["authorships"])
        
        # Extract bibliographic info
        if "biblio" in openalex_data:
            biblio = openalex_data["biblio"]
            metadata["volume"] = biblio.get("volume")
            metadata["issue"] = biblio.get("issue")
            metadata["start_page"] = biblio.get("first_page")
            metadata["end_page"] = biblio.get("last_page")
        
        # Extract language
        if "language" in openalex_data:
            metadata["language"] = openalex_data["language"]
        
        # Extract publication date
        if "publication_date" in openalex_data:
            metadata["date"] = openalex_data["publication_date"]
        
        # Extract URLs
        if "best_oa_location" in openalex_data and openalex_data["best_oa_location"]:
            metadata["landing_page_url"] = openalex_data["best_oa_location"].get("landing_page_url")
            metadata["pdf_url"] = openalex_data["best_oa_location"].get("pdf_url")
        
        # Extract topic information
        if "primary_topic" in openalex_data and openalex_data["primary_topic"]:
            metadata["topic_domain"] = openalex_data["primary_topic"].get("domain", {}).get("display_name")
            metadata["field"] = openalex_data["primary_topic"].get("field", {}).get("display_name")
            metadata["subfield"] = openalex_data["primary_topic"].get("subfield", {}).get("display_name")
            metadata["topic"] = openalex_data["primary_topic"].get("display_name")
            metadata["score"] = openalex_data["primary_topic"].get("score")
        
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
    
    def _merge_metadata(self, base_metadata: Dict[str, Any], new_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.
        
        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from OpenAlex
            
        Returns:
            Dict[str, Any]: The merged metadata dictionary
        """
        merged = dict(base_metadata)  # Make a copy
        
        # Define which fields to prefer from OpenAlex vs. the base metadata
        preferred_from_openalex = {
            "abstractNote": True,
            "pdf_url": True,
            "landing_page_url": True,
            "topic_domain": True,
            "field": True,
            "subfield": True,
            "topic": True,
            "score": True
        }
        
        # Process each field in the new metadata
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue
                
            # Prefer OpenAlex data for certain fields or if the base metadata field is empty
            if key not in merged or is_empty_or_nan(merged[key]) or preferred_from_openalex.get(key, False):
                merged[key] = value
        
        return merged
    
    def _update_stats(self, original_metadata: Dict[str, Any], enriched_metadata: Dict[str, Any]) -> None:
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
        self.enrichment_stats['total_enriched'] += enriched_fields
        for key, count in field_counts.items():
            self.enrichment_stats['fields_enriched'][key] = self.enrichment_stats['fields_enriched'].get(key, 0) + count
