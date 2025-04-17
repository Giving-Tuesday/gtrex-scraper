"""
proquest_extractor.py

A domain-specific extractor for ProQuest (search.proquest.com) articles.
This extractor understands the specific structure of ProQuest pages
and extracts metadata like titles, authors, publication details, etc.
"""

import re
from typing import Any, Dict, Optional

import pandas as pd
from bs4 import BeautifulSoup

from ..base_extractor import BaseExtractor


class ProQuestExtractor(BaseExtractor):
    """
    Extracts metadata from ProQuest (search.proquest.com) article pages.
    ProQuest has specific HTML structure for article metadata which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from search.proquest.com and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from search.proquest.com
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "search.proquest.com" not in domain.lower() and "search.proquest.com" not in url.lower():
            return False
            
        try:
            # Use the BeautifulSoup object directly
            soup = content
                
            # Check if we can find the expected elements
            header_div = soup.find("div", class_="header_docview_page clearfix")
            return bool(header_div)
        except Exception:
            return False

    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from ProQuest article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            # Use the BeautifulSoup object directly
            soup = content
            
            # Parse ProQuest metadata
            extracted_metadata = self.parse_proquest(soup)
            
            # Return the extracted metadata
            return extracted_metadata
        except Exception as e:
            # If extraction fails, return None
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from search.proquest.com {url}: {e}")
            return None
    
    def parse_proquest(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Parse metadata from ProQuest page structure.
        
        Args:
            soup: The BeautifulSoup object to extract from
            
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        # Parse metadata from the ProQuest-style header block
        header_div = soup.find("div", class_="header_docview_page clearfix")

        # Initialize values
        title = None
        authors = []
        publicationTitle = None
        volume = None
        issue = None
        date = None
        start_page = None
        end_page = None

        # Title
        title_tag = header_div.find("h1", class_="documentTitle") if header_div else None
        title = title_tag.get_text(strip=True) if title_tag else None

        # Authors
        if header_div:
            author_spans = header_div.find_all("span", class_="author-name")
            for span in author_spans:
                name = span.get_text(strip=True)
                parts = name.split(",", 1)
                last = parts[0].strip()
                first = parts[1].strip() if len(parts) > 1 else ""
                authors.append({
                    "firstName": first,
                    "lastName": last,
                    "creatorType": "author"
                })

        # Publication title
        jnl_article = header_div.find("span", class_="jnlArticle") if header_div else None
        pub_title_span = jnl_article.find("span", class_="pub-tooltip-trigger") if jnl_article else None
        publicationTitle = pub_title_span.get_text(strip=True) if pub_title_span else None

        # Volume, issue, year, pages
        issue_info = jnl_article.get_text() if jnl_article else ""
        volume_match = re.search(r"Vol\.\s*(\d+)", issue_info)
        issue_match = re.search(r"Iss\.\s*(\d+)", issue_info)
        year_match = re.search(r"\(?(\d{4})\)", issue_info)
        pages_match = re.search(r":\s*(\d+)[–-](\d+)", issue_info)

        volume = volume_match.group(1) if volume_match else None
        issue = issue_match.group(1) if issue_match else None
        
        # Handle date conversion
        if year_match:
            try:
                date = pd.to_datetime(year_match.group(1), errors="coerce")
                # Convert pandas Timestamp to string if needed
                if date is not None:
                    date = date.strftime("%Y-%m-%d")
            except:
                date = year_match.group(1)  # Use the year string if conversion fails
                
        start_page = pages_match.group(1) if pages_match else None
        end_page = pages_match.group(2) if pages_match else None
        
        # Try to extract abstract
        abstract = None
        abstract_div = soup.find("div", class_="abstract") or soup.find("div", id="abstractArea")
        if abstract_div:
            abstract = abstract_div.get_text(strip=True)

        # Assemble metadata dict
        proquest_entry = {
            "title": title,
            "creators": authors,
            "publicationTitle": publicationTitle,
            "volume": volume,
            "issue": issue,
            "date": date,
            "start_page": start_page,
            "end_page": end_page,
            "language": "en",
            "itemType": "journalArticle"
        }
        
        # Add abstract if found
        if abstract:
            proquest_entry["abstractNote"] = abstract

        return proquest_entry
