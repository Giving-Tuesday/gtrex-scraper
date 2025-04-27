from pydantic import BaseModel, Field


class Creator(BaseModel):
    firstName: str = Field("", description="Given name(s) of the creator")
    lastName: str = Field("", description="Family name(s) of the creator")
    creatorType: str = Field("author", description="Role of the creator (e.g., author, editor)")


class MetadataExtraction(BaseModel):
    description: str = Field(..., description="A required summary of the work you must provide based on all available information")

    doi: str | None = Field(None, description="The Digital Object Identifier of the item")
    url: str | None = Field(None, description="URL where the full item was accessed (not catalog or abstract links)")
    pdf_url: str | None = Field(None, description="Direct link to the PDF")

    itemType: str | None = Field(None, description="The broad type of item used to determine citation format")
    creators: list[Creator] | None = Field(None, description="Individuals or entities associated with the work")
    tags: list[str] | None = Field(None, description="Keywords or subject headings")
    abstractNote: str | None = Field(None, description="The abstract/summary of the work (as provided by the work itself)")
    date: str | None = Field(None, description="Date of publication")

    publicationTitle: str | None = Field(None, description="Title of the periodical (journal, magazine, newspaper, etc.) containing the item")
    journalAbbreviation: str | None = Field(None, description="Abbreviated journal title")
    volume: str | None = Field(None, description="Volume number of the publication")
    issue: str | None = Field(None, description="Issue number of the periodical")
    language: str | None = Field(None, description="Language of publication (ISO code, e.g., en-US)")
    pages: str | None = Field(None, description="Page range or locator")
    ISSN: str | None = Field(None, description="International Standard Serial Number")

    libraryCatalog: str | None = Field(None, description="Catalog or database the item was imported from")
    accessDate: str | None = Field(None, description="Date an electronic resource was accessed")
    shortTitle: str | None = Field(None, description="Short form of the title (often without subtitle)")
    extra: str | None = Field(None, description="Miscellaneous extra information")

    university: str | None = Field(None, description="University granting the degree for a thesis")
    thesisType: str | None = Field(None, description="Type of report or thesis (e.g., doctoral dissertation)")
    numPages: str | None = Field(None, description="Number of pages in a book")
    ISBN: str | None = Field(None, description="International Standard Book Number")
    publisher: str | None = Field(None, description="Publisher of the item")
    genre: str | None = Field(None, description="Literary or document genre")
    series: str | None = Field(None, description="Name of a series containing multiple publications")

    repository: str | None = Field(None, description="Archive or repository where the item was found")
    archiveID: str | None = Field(None, description="Identifier in repository/archives")
    rights: str | None = Field(None, description="Copyright terms, license, or release status")
    institution: str | None = Field(None, description="Institution publishing the report or granting the degree")
    place: str | None = Field(None, description="Place of publication")
    archiveLocation: str | None = Field(None, description="Location of the item within an archive (e.g., box and folder)")

    proceedingsTitle: str | None = Field(None, description="Title of conference proceedings")
    conferenceName: str | None = Field(None, description="Name of the conference")
    bookTitle: str | None = Field(None, description="Title of the book/encyclopedia/dictionary that a section is published in")
    edition: str | None = Field(None, description="Edition statement (numeric as simple Arabic numeral, e.g., 2)")
    start_page: str | None = Field(None, description="First page number")
    end_page: str | None = Field(None, description="Last page number")

    date_published_print: str | None = Field(None, description="Print publication date")
    date_published_online: str | None = Field(None, description="Online publication date")
    ISSN_print: str | None = Field(None, description="Print ISSN")
    ISSN_electronic: str | None = Field(None, description="Electronic ISSN")
    ISBN_print: str | None = Field(None, description="Print ISBN")
    ISBN_electronic: str | None = Field(None, description="Electronic ISBN")