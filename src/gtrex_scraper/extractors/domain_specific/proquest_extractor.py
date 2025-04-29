"""
proquest_extractor.py

A domain-specific extractor for ProQuest (search.proquest.com) articles.
This extractor understands the specific structure of ProQuest pages
and extracts metadata like titles, authors, publication details, etc.
"""

import re
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup

from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import has_value

from ..base_extractor import BaseExtractor


class ProQuestExtractor(BaseExtractor):
    """
    Extracts metadata from ProQuest (search.proquest.com) article pages.
    ProQuest has specific HTML structure for article metadata which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    FIELD_MAP = {
        "Title": "title",
        "Author": "creators",
        "Year": "date",
        "Publication year": "date",
        "Publisher": "publisher",
        "ISBN": "ISBN",
        "Source type": "itemType",
        "Language of publication": "language",
        "Copyright": "rights",
        "DOI": "doi",
    }
    PATTERNS = {
        "volume": re.compile(r"Vol\.\s*(\d+)"),
        "issue": re.compile(r"Iss\.\s*(\d+)"),
        "year": re.compile(r"\(?(\d{4})\)"),
        "pages": re.compile(r":\s*(\d+)[–-](\d+)")
    }

    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from search.proquest.com and the content contains
        any of the expected elements for either parsing method.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        # Check if domain is from search.proquest.com
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "proquest.com" not in domain.lower() and "proquest.com" not in url.lower():
            return False
            
        try:
            return any([has_value(self.parse_proquest_docview(soup)), has_value(self.parse_proquest_openview(soup))])
        except Exception:
            return False
    
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from ProQuest article pages by trying both parsing methods
        and combining the results, with preference for docview values on conflicts.
        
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
            extracted_metadata = {}
            
            try:
                openview_metadata = self.parse_proquest_openview(soup)
                if openview_metadata:
                    extracted_metadata.update(openview_metadata)
            except Exception as e:
                print(f"Error in parse_proquest_openview: {e}")
            
            try:
                docview_metadata = self.parse_proquest_docview(soup)
                if docview_metadata:
                    if extracted_metadata.get("creators") is not None:
                        docview_metadata.pop("creators", None)
                    extracted_metadata.update(docview_metadata)
            except Exception as e:
                print(f"Error in parse_proquest_docview: {e}")
                
            if not extracted_metadata:
                return self.create_response(errors=["No metadata could be extracted"])
                
            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from search.proquest.com {url}: {str(e)}"]
            )
        
    def parse_proquest_openview(self, soup: BeautifulSoup) -> dict[str, Any]:
        """
        Parse metadata from ProQuest page structure.

        Args:
            soup: The BeautifulSoup object to extract from

        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        header_div = soup.find("div", class_="header_docview_page clearfix")

        result = {
            "title": None,
            "creators": [],
            "abstractNote": None,
            "publicationTitle": None,
            "place": None,
            "publisher": None,
            "date": None,
            "volume": None,
            "issue": None,
            "start_page": None,
            "end_page": None,
            "itemType": None
        }

        # Title
        if header_div:
            title_tag = header_div.find("h1", class_="documentTitle")
            if title_tag:
                result["title"] = title_tag.get_text(strip=True)

        # Authors
        if header_div:
            author_span = header_div.find("span", class_="truncatedAuthor")
            if author_span:
                for name in author_span.get_text(strip=True).rstrip('.\u2009 ').split(';'):
                    parts = name.split(",", 1)
                    last = parts[0].strip()
                    first = parts[1].strip() if len(parts) > 1 else ""
                    result["creators"].append({
                        "firstName": first,
                        "lastName": last,
                        "creatorType": "author"
                    })

        # Abstract
        abstract_div = soup.find("div", class_="abstract") or soup.find("div", id="abstractArea")
        if abstract_div:
            result["abstractNote"] = abstract_div.get_text(strip=True)

        # Publication info block
        authors_tag = soup.find("span", class_="scholUnivAuthors")
        if not authors_tag:
            return result

        publication_info = authors_tag.next_sibling
        if not publication_info:
            return result

        # Journal article with bold title and place
        strongs = publication_info.find_all("strong")
        if strongs:
            texts = [s.get_text(strip=True).lstrip(";").strip() for s in strongs]
            result["publicationTitle"] = texts[0]
            result["place"]            = texts[1] if len(texts) > 1 else None

            issue_info = publication_info.get_text()
            vol_m = self.PATTERNS["volume"].search(issue_info)
            iss_m = self.PATTERNS["issue"].search(issue_info)
            yr_m  = self.PATTERNS["year"].search(issue_info)
            pg_m  = self.PATTERNS["pages"].search(issue_info)

            if vol_m:
                result["volume"] = vol_m.group(1)
            if iss_m:
                result["issue"] = iss_m.group(1)
            if yr_m:
                try:
                    d = pd.to_datetime(yr_m.group(0), errors="coerce")
                    result["date"] = d.strftime("%Y-%m-%d") if not pd.isna(d) else yr_m.group(0)
                except ValueError:
                    result["date"] = yr_m.group(0)
            if pg_m:
                result["start_page"], result["end_page"] = pg_m.group(1), pg_m.group(2)

            result["itemType"] = "Journal Article"
            return result

        # Dissertation or thesis
        if "dissertpub" in publication_info.get("class", []):
            segments = [
                seg.strip().strip(".")
                for seg in publication_info.get_text().split("\u2009")
                if seg.strip()
            ]
            if len(segments) > 0:
                result["publicationTitle"] = segments[0]
                result["place"] = segments[0].split("(", 1)[-1].rstrip(")") if "(" in segments[0] else None
            if len(segments) > 1:
                result["publisher"] = segments[1]
            if len(segments) > 2:
                result["date"] = segments[2]
            result["itemType"] = "Dissertation or Thesis"
            return result

        # Fallback
        result["publicationTitle"] = publication_info.get_text(strip=True)
        return result

    
    def parse_proquest_docview(self, soup: BeautifulSoup) -> dict[str, Any]:
        """
        Parse metadata from ProQuest page structure.
        Args:
            soup: The BeautifulSoup object to extract from
        Returns:
            Dict[str, Any]: A dictionary containing metadata fields
        """
        citation_info = soup.find("div",class_='docViewFullCitation')
        if citation_info:
            info = {data.find_previous_sibling("div", class_="display_record_indexing_fieldname").get_text(strip=True): data.get_text(strip=True)
                    for data in citation_info.find_all("div", class_="display_record_indexing_data")
                    if data.find_previous_sibling("div", class_="display_record_indexing_fieldname")}
        else:
            info = {}
        
        final_info = {new_key: info[old_key] for old_key, new_key in self.FIELD_MAP.items() if old_key in info}

        if "Source type" in info:
            final_info["thesisType"] = info["Source type"]

        abstract = soup.find("div", class_='abstract')
        if abstract:
            final_info['abstractNote'] = abstract.get_text(strip=True)
        else:
            mstar_div = soup.find("div", id=re.compile('_field_MSTAR_'))
            if mstar_div:
                final_info['abstractNote'] = mstar_div.get_text(strip=True)

        return final_info
