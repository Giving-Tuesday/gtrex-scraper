"""
informit_extractor.py

A domain-specific extractor for Informit (informit.org) articles.
This extractor understands the specific structure of Informit pages
and extracts metadata like abstracts and keywords.
"""


from gtrex_scraper.core.priorities import PRIORITY_DOMAIN_SPECIFIC
from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..base_extractor import BaseExtractor


class InformitExtractor(BaseExtractor):
    """
    Extracts metadata from Informit (informit.org) article pages.
    Informit has specific HTML structure for abstracts which this extractor targets.
    """
    IO_BOUND = False
    PRIORITY = PRIORITY_DOMAIN_SPECIFIC
    
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determine if this extractor can extract metadata from the given content.
        It can extract if the domain is from search.informit.org and the content contains
        the expected elements.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Get the soup object from the fetcher response
        soup = fetcher_response.soup
        if not soup:
            return False
            
        # Check if domain is from search.informit.org
        url = fetcher_response.article_metadata.get("url", "")
        domain = fetcher_response.article_metadata.get("domain", "")
        
        if "search.informit.org" not in domain.lower() and "search.informit.org" not in url.lower():
            return False
        else:
            return True
            
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from Informit article pages.
        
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

            return self.create_response(metadata=extracted_metadata)
        except Exception as e:
            # If extraction fails, return error response
            url = fetcher_response.article_metadata.get("url", "unknown")
            return self.create_response(
                errors=[f"Error extracting metadata from search.informit.org {url}: {str(e)}"]
            )
