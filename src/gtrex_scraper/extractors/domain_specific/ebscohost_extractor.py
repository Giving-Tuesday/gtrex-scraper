"""
ebscohost_extractor.py

A domain-specific extractor for EBSCO Host articles.
This extractor understands the specific structure of EBSCO Host pages
and extracts metadata from their JSON data.
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...utils.utils import find_largest_json_dict
from ..base_extractor import BaseExtractor


class EbscoHostExtractor(BaseExtractor):
    """
    Extracts metadata from EBSCO Host article pages.
    EBSCO Host stores article metadata in a JSON script tag that contains
    detailed information about the article.
    """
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
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from EBSCO Host and the content contains
        the required JSON script tag.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from EBSCO Host
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "search.ebscohost.com" not in domain.lower() and "search.ebscohost.com" not in url.lower():
            return False
            
        try:
            soup = content
            # Check if the JSON script tag exists
            script = soup.find("script", type="application/json")
            return bool(script and script.decode_contents())
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from EBSCO Host article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
            
            # Find and parse the JSON data
            script = soup.find("script", type="application/json")
            if not script or not script.decode_contents():
                return None
                
            data = json.loads(find_largest_json_dict(script.decode_contents()))
            item_data = data['props']['pageProps']['data']['item']
            
            # Transform the data to our metadata format
            return self._transform_ebscohost_data(item_data)
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from EBSCO Host {url}: {e}")
            return None
    
    def _transform_ebscohost_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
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
    
    def _extract_creators(self, authors: List[str]) -> List[Dict[str, str]]:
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