"""
ebscohost_extractor.py

A domain-specific extractor for EBSCO Host articles.
This extractor understands the specific structure of EBSCO Host pages
and extracts metadata from their JSON data.
"""

import json
from datetime import datetime
from typing import Any

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import find_largest_json_dict

from ..base_extractor import BaseExtractor


class EbscoHostExtractor(BaseExtractor):
    """
    Extracts metadata from EBSCO Host article pages.
    EBSCO Host stores article metadata in a JSON script tag that contains
    detailed information about the article.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    # Map EBSCO Host publication types to standardized item types
    TYPE_MAP = {
        "Academic Journal": "journalArticle",
        "Magazine": "magazineArticle",
        "News": "newspaperArticle",
        "Book": "book",
        "Book Chapter": "bookSection",
        "Conference Paper": "conferencePaper",
        "Report": "report",
        "Thesis": "thesis"
    }
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from EBSCO Host and the content contains
        the required JSON script tag.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        # Check if domain is from EBSCO Host
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "search.ebscohost.com" not in domain.lower() and "search.ebscohost.com" not in url.lower():
            return False
            
        try:
            # Check if the JSON script tag exists
            script = soup.find("script", type="application/json")
            return bool(script and script.decode_contents())
        except Exception:
            return False

    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from EBSCO Host article pages.
        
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
            
            # Find and parse the JSON data
            script = soup.find("script", type="application/json")
            if not script or not script.decode_contents():
                return self.create_response(errors=["No JSON data found in script tag"])
                
            data = json.loads(find_largest_json_dict(script.decode_contents()))
            item_data = data['props']['pageProps']['data']['item']
            
            # Transform the data to our metadata format
            metadata = self._transform_ebscohost_data(item_data)
            return self.create_response(metadata=metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from EBSCO Host {url}: {str(e)}"]
            )
    
    def _transform_ebscohost_data(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Transform EBSCO Host data to metadata dictionary.
        
        Args:
            data: The EBSCO Host data
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        metadata = {}
        
        # Extract from itemInfo
        item_info = data.get('itemInfo', {})
        metadata["title"] = item_info.get('title')
        metadata["abstractNote"] = item_info.get('ab')
        metadata["doi"] = item_info.get('doi')
        metadata["ISSN"] = item_info.get('issn')
        metadata["publicationTitle"] = item_info.get('jtitle')
        
        # Handle page information
        page = item_info.get('page')
        if page:
            # Check if page contains a range (e.g., "56-62")
            if '-' in page:
                parts = page.split('-')
                metadata["start_page"] = parts[0]
                metadata["end_page"] = parts[1]
                metadata["pages"] = page
            else:
                metadata["start_page"] = page
                metadata["pages"] = page
        
        # Extract subjects/tags
        subjects = item_info.get('subjects')
        if subjects:
            metadata["tags"] = [tag.strip() for tag in subjects.split(';')]
        
        # Extract from pubInfo
        pub_info = data.get('pubInfo', {})
        metadata["volume"] = pub_info.get('volume')
        metadata["issue"] = pub_info.get('issue')
        
        # Format date from year, month, day
        year = pub_info.get('year')
        month = pub_info.get('month')
        day = pub_info.get('day')
        
        if year:
            try:
                date_str = f"{year}-{month or '01'}-{day or '01'}"
                # Validate date format
                datetime.strptime(date_str, "%Y-%m-%d")
                metadata["date"] = date_str
            except (ValueError, TypeError):
                # Fallback to just the year if full date is invalid
                metadata["date"] = str(year)
        
        # Map publication type to itemType
        pub_type = data.get('pubType')
        if pub_type:
            metadata["itemType"] = self.TYPE_MAP.get(pub_type, "journalArticle")  # Default to journalArticle
        
        # Extract authors
        authors = data.get('authors', [])
        if authors:
            metadata["creators"] = self._extract_creators(authors)
        
        # Extract URL
        metadata["url"] = data.get('url')
        
        return metadata
    
    def _extract_creators(self, authors: list[str]) -> list[dict[str, str]]:
        """
        Extract creators from EBSCO Host author data.
        
        Args:
            authors: The author data from EBSCO Host
            
        Returns:
            List[Dict[str, str]]: A list of creator dictionaries
        """
        creators = []
        
        for author in authors:
            if not author:
                continue
                
            creator = {"firstName": "", "lastName": "", "creatorType": "author"}
            
            # Check if author is in "Last, First" format
            if ',' in author:
                parts = author.split(',', 1)
                creator['lastName'] = parts[0].strip()
                creator['firstName'] = parts[1].strip() if len(parts) > 1 else ""
            # Otherwise assume "First Last" format
            else:
                parts = author.split()
                if len(parts) > 1:
                    creator['firstName'] = ' '.join(parts[:-1])
                    creator['lastName'] = parts[-1]
                else:
                    creator['lastName'] = author
            
            creators.append(creator)
        
        return creators
