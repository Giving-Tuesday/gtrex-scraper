"""
metadata.py

Contains Python data models (e.g., classes or typed dictionaries)
that represent the common metadata format within the refactored scraper.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


@dataclass
class Creator:
    firstName: str = ""
    lastName: str = ""
    creatorType: str = "author"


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
    creators: Optional[list[Creator]] = None
    tags: Optional[list[str]] = None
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
