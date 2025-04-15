"""
metadata.py

Contains Python data models (e.g., classes or typed dictionaries)
that represent the common metadata format within the refactored scraper.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict
from pydantic import BaseModel
from datetime import datetime

@dataclass
class Creator:
    firstName: str = ""
    lastName: str = ""
    creatorType: str = "author"

@dataclass
class Metadata:
    """
    A dataclass representing the standardized metadata fields
    that might be extracted by the new scraping architecture.
    """
    title: Optional[str] = None
    abstractNote: Optional[str] = None
    url: Optional[str] = None
    doi: Optional[str] = None
    creators: List[Creator] = field(default_factory=list)
    publicationTitle: Optional[str] = None
    publisher: Optional[str] = None
    date: Optional[str] = None
    language: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    start_page: Optional[str] = None
    end_page: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    # You can add any other relevant fields that your system needs here

    def to_dict(self) -> Dict:
        """
        Convert this metadata object to a dictionary representation.
        """
        return {
            "title": self.title,
            "abstractNote": self.abstractNote,
            "url": self.url,
            "doi": self.doi,
            "creators": [creator.__dict__ for creator in self.creators],
            "publicationTitle": self.publicationTitle,
            "publisher": self.publisher,
            "date": self.date,
            "language": self.language,
            "volume": self.volume,
            "issue": self.issue,
            "start_page": self.start_page,
            "end_page": self.end_page,
            "tags": self.tags,
        }


class MetadataItem(BaseModel):
    page_number: int
    title: str
    link: Optional[str] = None
    id: Optional[str] = None
    article_citation_id: Optional[str] = None
    authors_source: str
    author_citation_id: Optional[str] = None
    description: str
    other_links: Optional[dict] = None
    cited_by: Optional[float] = None
    unique_id: str
    doi: Optional[str] = None
    domain: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    cached_url: Optional[str] = None
    key: Optional[str] = None
    version: Optional[float] = None
    itemType: Optional[str] = None
    creators: Optional[list] = None
    tags: Optional[list] = None
    abstractNote: Optional[str] = None
    date: Optional[datetime] = None
    publicationTitle: Optional[str] = None
    journalAbbreviation: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    language: Optional[str] = None
    pages: Optional[str] = None
    ISSN: Optional[str] = None
    libraryCatalog: Optional[str] = None
    accessDate: Optional[str] = None
    shortTitle: Optional[str] = None
    extra: Optional[str] = None
    university: Optional[str] = None
    thesisType: Optional[str] = None
    numPages: Optional[str] = None
    ISBN: Optional[str] = None
    publisher: Optional[str] = None
    genre: Optional[str] = None
    series: Optional[str] = None
    repository: Optional[str] = None
    archiveID: Optional[str] = None
    rights: Optional[str] = None
    institution: Optional[str] = None
    place: Optional[str] = None
    archiveLocation: Optional[str] = None
    proceedingsTitle: Optional[str] = None
    conferenceName: Optional[str] = None
    bookTitle: Optional[str] = None
    edition: Optional[str] = None
    start_page: Optional[str] = None
    end_page: Optional[str] = None
    topic_domain: Optional[str] = None
    field: Optional[str] = None
    subfield: Optional[str] = None
    topic: Optional[str] = None
    score: Optional[float] = None
    landing_page_url: Optional[str] = None
    date_published_print: Optional[datetime] = None
    date_published_online: Optional[datetime] = None
    ISSN_print: Optional[str] = None
    ISSN_electronic: Optional[str] = None
    ISBN_print: Optional[str] = None
    ISBN_electronic: Optional[str] = None
