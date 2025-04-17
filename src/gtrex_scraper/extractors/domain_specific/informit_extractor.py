"""
informit_extractor.py

A domain-specific extractor for Informit (informit.org) articles.
This extractor understands the specific structure of Informit pages
and extracts metadata like abstracts and keywords.
"""

from typing import Any, Dict, Optional

from ..base_extractor import BaseExtractor


class InformitExtractor(BaseExtractor):
    """
    Extracts metadata from Informit (informit.org) article pages.
    Informit has specific HTML structure for abstracts which this extractor targets.
    """
    
    def can_extract(self, content: Any, metadata: Dict[str, Any]) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from search.informit.org and the content contains
        the expected elements.
        
        Args:
            content: The content to analyze, typically a BeautifulSoup object
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        if not content or not metadata:
            return False
            
        # Check if domain is from search.informit.org
        url = metadata.get("url", "")
        domain = metadata.get("domain", "")
        
        if "search.informit.org" not in domain.lower() and "search.informit.org" not in url.lower():
            return False
        else:
            return True
            
    def extract(self, content: Any, metadata: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from Guilford Journals article pages.
        
        Args:
            content: The BeautifulSoup object to extract metadata from
            metadata: The metadata dictionary containing information such as 'url' and 'domain'
            
        Returns:
            Optional[Dict[str, Any]]: A dictionary containing metadata fields or None if extraction fails
        """
        try:
            soup = content
            import re

            extracted_metadata = {
                "abstractNote": None,
                "publicationTitle": None,
                "ISSN_print": None,
                "volume": None,
                "issue": None,
                "date": None,
                "start_page": None,
                "end_page": None,
                "language": None,
                "tags": None
            }

            abstract_element = soup.find("div", class_='abstractSection')
            if abstract_element:
                extracted_metadata["abstractNote"] = abstract_element.get_text(strip=True)
                
            publication_details = soup.find("div", id='pane-pcw-details')
            if publication_details:
                for li in publication_details.select("ul.publication-details__list > li"):
                    label = li.select_one("span.label")
                    info = li.select_one("span.info")
                    if not (label and info):
                        continue
                    label_text = label.get_text(strip=True).lower()
                    value = info.get_text(strip=True)

                    if "journal" in label_text:
                        extracted_metadata["publicationTitle"] = value
                    elif "issn (print)" in label_text:
                        extracted_metadata["ISSN_print"] = value
                    elif "volume" in label_text:
                        combined_text = li.get_text(separator=" ", strip=True)
                        match = re.search(r"volume[:\s]+(\d+)", combined_text, re.IGNORECASE)
                        if match:
                            extracted_metadata["volume"] = match.group(1)
                        match = re.search(r"issue[:\s]+(\d+)", combined_text, re.IGNORECASE)
                        if match:
                            extracted_metadata["issue"] = match.group(1)
                    elif "date of publication" in label_text:
                        extracted_metadata["date"] = value
                    elif "page range" in label_text:
                        if "-" in value:
                            start, end = value.split("-")
                            extracted_metadata["start_page"] = start.strip()
                            extracted_metadata["end_page"] = end.strip()
                    elif "language" in label_text:
                        extracted_metadata["language"] = value

                tags = publication_details.find("div", class_='topical-index')
                if tags:
                    extracted_metadata['tags'] = tags.get_text(separator='\n').split('\n')

            return extracted_metadata
        except Exception as e:
            url = metadata.get("url", "unknown")
            print(f"Error extracting metadata from search.informit.org {url}: {e}")
            return None
