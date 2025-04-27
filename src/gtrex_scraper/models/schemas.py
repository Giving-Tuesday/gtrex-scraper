METADATA_EXTRACTION_SCHEMA = {
    "format": {
        "type": "json_schema",
        "name": "output_schema",
        "schema": {
            "$defs": {
                "Creator": {
                    "properties": {
                        "firstName": {
                            "description": "Given name(s) of the creator",
                            "title": "Firstname",
                            "type": "string"
                        },
                        "lastName": {
                            "description": "Family name(s) of the creator",
                            "title": "Lastname",
                            "type": "string"
                        },
                        "creatorType": {
                            "description": "Role of the creator (e.g., author, editor)",
                            "title": "Creatortype",
                            "type": "string"
                        }
                    },
                    "title": "Creator",
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "firstName",
                        "lastName",
                        "creatorType"
                    ]
                }
            },
            "properties": {
                "description": {
                    "description": "A required summary of the work you must provide based on all available information",
                    "title": "Description",
                    "type": "string"
                },
                "doi": {
                   "type": ["string", "null"],
                    "description": "The Digital Object Identifier of the item",
                    "title": "Doi"
                },
                "url": {
                   "type": ["string", "null"],
                    "description": "URL where the full item was accessed (not catalog or abstract links)",
                    "title": "Url"
                },
                "pdf_url": {
                   "type": ["string", "null"],
                    "description": "Direct link to the PDF",
                    "title": "Pdf Url"
                },
                "itemType": {
                   "type": ["string", "null"],
                    "description": "The broad type of item used to determine citation format",
                    "title": "Itemtype"
                },
                "creators": {
                    "items": {
                        "$ref": "#/$defs/Creator"
                    },
                    "type": ["array", "null"],
                    "description": "Individuals or entities associated with the work",
                    "title": "Creators"
                },
                "tags": {
                    "items": {"type": "string"},
                    "type": ["array", "null"],
                    "description": "Keywords or subject headings",
                    "title": "Tags"
                },
                "abstractNote": {
                   "type": ["string", "null"],
                    "description": "The abstract/summary of the work (as provided by the work itself)",
                    "title": "Abstractnote"
                },
                "date": {
                   "type": ["string", "null"],
                    "description": "Date of publication",
                    "title": "Date"
                },
                "publicationTitle": {
                   "type": ["string", "null"],
                    "description": "Title of the periodical (journal, magazine, newspaper, etc.) containing the item",
                    "title": "Publicationtitle"
                },
                "journalAbbreviation": {
                   "type": ["string", "null"],
                    "description": "Abbreviated journal title",
                    "title": "Journalabbreviation"
                },
                "volume": {
                   "type": ["string", "null"],
                    "description": "Volume number of the publication",
                    "title": "Volume"
                },
                "issue": {
                   "type": ["string", "null"],
                    "description": "Issue number of the periodical",
                    "title": "Issue"
                },
                "language": {
                   "type": ["string", "null"],
                    "description": "Language of publication (ISO code, e.g., en-US)",
                    "title": "Language"
                },
                "pages": {
                   "type": ["string", "null"],
                    "description": "Page range or locator",
                    "title": "Pages"
                },
                "ISSN": {
                   "type": ["string", "null"],
                    "description": "International Standard Serial Number",
                    "title": "Issn"
                },
                "libraryCatalog": {
                   "type": ["string", "null"],
                    "description": "Catalog or database the item was imported from",
                    "title": "Librarycatalog"
                },
                "accessDate": {
                   "type": ["string", "null"],
                    "description": "Date an electronic resource was accessed",
                    "title": "Accessdate"
                },
                "shortTitle": {
                   "type": ["string", "null"],
                    "description": "Short form of the title (often without subtitle)",
                    "title": "Shorttitle"
                },
                "extra": {
                   "type": ["string", "null"],
                    "description": "Miscellaneous extra information",
                    "title": "Extra"
                },
                "university": {
                   "type": ["string", "null"],
                    "description": "University granting the degree for a thesis",
                    "title": "University"
                },
                "thesisType": {
                   "type": ["string", "null"],
                    "description": "Type of report or thesis (e.g., doctoral dissertation)",
                    "title": "Thesistype"
                },
                "numPages": {
                   "type": ["string", "null"],
                    "description": "Number of pages in a book",
                    "title": "Numpages"
                },
                "ISBN": {
                   "type": ["string", "null"],
                    "description": "International Standard Book Number",
                    "title": "Isbn"
                },
                "publisher": {
                   "type": ["string", "null"],
                    "description": "Publisher of the item",
                    "title": "Publisher"
                },
                "genre": {
                   "type": ["string", "null"],
                    "description": "Literary or document genre",
                    "title": "Genre"
                },
                "series": {
                   "type": ["string", "null"],
                    "description": "Name of a series containing multiple publications",
                    "title": "Series"
                },
                "repository": {
                   "type": ["string", "null"],
                    "description": "Archive or repository where the item was found",
                    "title": "Repository"
                },
                "archiveID": {
                   "type": ["string", "null"],
                    "description": "Identifier in repository/archives",
                    "title": "Archiveid"
                },
                "rights": {
                   "type": ["string", "null"],
                    "description": "Copyright terms, license, or release status",
                    "title": "Rights"
                },
                "institution": {
                   "type": ["string", "null"],
                    "description": "Institution publishing the report or granting the degree",
                    "title": "Institution"
                },
                "place": {
                   "type": ["string", "null"],
                    "description": "Place of publication",
                    "title": "Place"
                },
                "archiveLocation": {
                   "type": ["string", "null"],
                    "description": "Location of the item within an archive (e.g., box and folder)",
                    "title": "Archivelocation"
                },
                "proceedingsTitle": {
                   "type": ["string", "null"],
                    "description": "Title of conference proceedings",
                    "title": "Proceedingstitle"
                },
                "conferenceName": {
                   "type": ["string", "null"],
                    "description": "Name of the conference",
                    "title": "Conferencename"
                },
                "bookTitle": {
                   "type": ["string", "null"],
                    "description": "Title of the book/encyclopedia/dictionary that a section is published in",
                    "title": "Booktitle"
                },
                "edition": {
                   "type": ["string", "null"],
                    "description": "Edition statement (numeric as simple Arabic numeral, e.g., 2)",
                    "title": "Edition"
                },
                "start_page": {
                   "type": ["string", "null"],
                    "description": "First page number",
                    "title": "Start Page"
                },
                "end_page": {
                   "type": ["string", "null"],
                    "description": "Last page number",
                    "title": "End Page"
                },
                "date_published_print": {
                   "type": ["string", "null"],
                    "description": "Print publication date",
                    "title": "Date Published Print"
                },
                "date_published_online": {
                   "type": ["string", "null"],
                    "description": "Online publication date",
                    "title": "Date Published Online"
                },
                "ISSN_print": {
                   "type": ["string", "null"],
                    "description": "Print ISSN",
                    "title": "Issn Print"
                },
                "ISSN_electronic": {
                   "type": ["string", "null"],
                    "description": "Electronic ISSN",
                    "title": "Issn Electronic"
                },
                "ISBN_print": {
                   "type": ["string", "null"],
                    "description": "Print ISBN",
                    "title": "Isbn Print"
                },
                "ISBN_electronic": {
                   "type": ["string", "null"],
                    "description": "Electronic ISBN",
                    "title": "Isbn Electronic"
                }
            },
            "required": [
                "description",
                "doi",
                "url",
                "pdf_url",
                "itemType",
                "creators",
                "tags",
                "abstractNote",
                "date",
                "publicationTitle",
                "journalAbbreviation",
                "volume",
                "issue",
                "language",
                "pages",
                "ISSN",
                "libraryCatalog",
                "accessDate",
                "shortTitle",
                "extra",
                "university",
                "thesisType",
                "numPages",
                "ISBN",
                "publisher",
                "genre",
                "series",
                "repository",
                "archiveID",
                "rights",
                "institution",
                "place",
                "archiveLocation",
                "proceedingsTitle",
                "conferenceName",
                "bookTitle",
                "edition",
                "start_page",
                "end_page",
                "date_published_print",
                "date_published_online",
                "ISSN_print",
                "ISSN_electronic",
                "ISBN_print",
                "ISBN_electronic"
            ],
            "title": "MetadataExtraction",
            "type": "object",
            "additionalProperties": False
        },
        "strict": True
    }
}