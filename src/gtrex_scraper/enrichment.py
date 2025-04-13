import asyncio
import html
import aiohttp
import pandas as pd
import json
import re
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
import requests
from curl_cffi import requests as curl_requests
from .logging_setup import setup_logger
from .utils import PROJECT_DIR

class MetadataEnricher:
    """
    Class for enriching metadata from the cleaned_zotero_metadata table
    using various external APIs: CrossRef, OpenAlex, JSTOR, and SSRN.
    """
    
    def __init__(self, headers=None):
        """
        Initialize the MetadataEnricher with optional headers for API requests.
        
        Args:
            headers: Optional dictionary of HTTP headers to use for requests
        """
        self.headers = headers or {
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }
        self.logger = setup_logger(name='MetadataEnricher', log_file=PROJECT_DIR / 'scraper.log')
        self.enrichment_stats = {
            'jstor': 0,
            'ssrn': 0,
            'openalex': 0,
            'crossref': 0
        }
    
    @staticmethod
    def reconstruct_text(word_indices):
        if word_indices is None or pd.isna(word_indices):
            return word_indices
        n = max(index for positions in word_indices.values() for index in positions) + 1
        tokens = [None] * n
        for word, indices in word_indices.items():
            for i in indices:
                tokens[i] = word
        return " ".join(token or "" for token in tokens)
        
    async def fetch_all(self, dois, catalog="openalex"):
        async with aiohttp.ClientSession() as s:
            if catalog == "openalex":
                tasks = [
                    s.get(
                        "https://api.openalex.org/works",
                        params={
                            "filter": f"doi:{'|'.join(dois[i:i+100])}",
                            "per-page": 100,
                            "mailto": "you@example.com"
                        }
                    )
                    for i in range(0, len(dois), 100)
                ]
                responses = await asyncio.gather(*tasks)
                return [
                    item
                    for resp in responses
                    for item in (await resp.json())["results"]
                ]
            elif catalog == "crossref":
                semaphore = asyncio.Semaphore(3)
                results = []
                
                async def fetch_with_backoff(url, max_retries=5, base_delay=1):
                    """Fetch with exponential backoff for rate limiting"""
                    retries = 0
                    while retries <= max_retries:
                        try:
                            async with semaphore:
                                response = await s.get(url)

                                if response.status == 429:
                                    retry_after = int(response.headers.get('Retry-After', retries + 1))
                                    delay = max(base_delay * (2 ** retries), retry_after)
                                    self.logger.warning(f"Rate limited by CrossRef. Retrying after {delay} seconds...")
                                    await asyncio.sleep(delay)
                                    retries += 1
                                    continue
                                
                                if response.status == 200:
                                    data = await response.json()
                                    return data["message"]["items"]
                                
                                self.logger.error(f"CrossRef API error: {response.status} - {await response.text()}")
                                return []
                                
                        except Exception as e:
                            delay = base_delay * (2 ** retries)
                            self.logger.error(f"Error fetching from CrossRef: {str(e)}. Retrying after {delay} seconds...")
                            await asyncio.sleep(delay)
                            retries += 1
                    
                    self.logger.error(f"Failed to fetch from CrossRef after {max_retries} retries")
                    return []
                
                # Process DOIs in batches with delays between batches
                for i in range(0, len(dois), 100):
                    quoted = quote("doi:" + ",doi:".join(dois[i:i+100]))
                    url = f"https://api.crossref.org/works?filter={quoted}&rows={len(dois[i:i+100])}"
                    
                    # Add a small delay between batch creations to avoid overwhelming the API
                    if i > 0:
                        await asyncio.sleep(1)
                    
                    batch_results = await fetch_with_backoff(url)
                    results.extend(batch_results)
                    
                    # Add a delay after processing each batch
                    await asyncio.sleep(2)
                
                return results
        
    def transform_openalex_to_zotero_df(self, df):
        df = df.copy()
        type_crossref_to_itemType = {
            'book-section': 'bookSection',
            'monograph': 'book',
            'report-component': 'report',
            'report': 'report',
            'peer-review': 'document',
            'book-track': 'book',
            'journal-article': 'journalArticle',
            'book-part': 'bookSection',
            'other': 'other',
            'book': 'book',
            'journal-volume': 'journalArticle',
            'book-set': 'book',
            'reference-entry': 'encyclopediaArticle',
            'proceedings-article': 'conferencePaper',
            'journal': 'journalArticle',
            'component': 'document',
            'book-chapter': 'bookSection',
            'proceedings-series': 'conferencePaper',
            'report-series': 'report',
            'proceedings': 'conferencePaper',
            'database': 'dataset',
            'standard': 'document',
            'reference-book': 'encyclopediaArticle',
            'posted-content': 'manuscript',
            'journal-issue': 'journalArticle',
            'dissertation': 'thesis',
            'grant': 'document',
            'dataset': 'dataset',
            'book-series': 'book',
            'edited-book': 'book'
        }

        def extract_creators(authorships):
            creators = []
            for entry in authorships:
                name = entry.get("author", {}).get("display_name", "")
                parts = name.split(" ", 1)
                creators.append({
                    "firstName": parts[0] if parts else "",
                    "lastName": parts[1] if len(parts) > 1 else "",
                    "creatorType": "author"
                })
            return creators

        df["abstractNote"] = df.pop("abstract_inverted_index").map(self.reconstruct_text)
        df["doi"] = df["doi"].str.replace("https://doi.org/", "", regex=False)
        df["doi"] = df["doi"].where(df["doi"].str.startswith("10."))
        df['itemType'] = df['type_crossref'].map(lambda x: type_crossref_to_itemType.get(x, x))
        df["creators"] = df["authorships"].apply(extract_creators)

        df["volume"] = df["biblio"].str["volume"]
        df["issue"] = df["biblio"].str["issue"]
        df["start_page"] = df["biblio"].str["first_page"]
        df["end_page"] = df["biblio"].str["last_page"]

        df["landing_page_url"] = df["best_oa_location"].str["landing_page_url"]
        df["pdf_url"] = df["best_oa_location"].str["pdf_url"]

        df["topic_domain"] = df["primary_topic"].str["domain"].str["display_name"]
        df["field"] = df["primary_topic"].str["field"].str["display_name"]
        df["subfield"] = df["primary_topic"].str["subfield"].str["display_name"]
        df["topic"] = df["primary_topic"].str["display_name"]
        df["score"] = df["primary_topic"].str["score"]
        df = df.map((lambda x: html.unescape(x) if isinstance(x, str) else x))

        return df[[
            "doi", "language", "abstractNote", "publication_date", "itemType", "creators",
            "volume", "issue", "start_page", "end_page", "topic_domain", "field",
            "subfield", "topic", "score",
            "landing_page_url", "pdf_url"
        ]].rename(columns={"publication_date": "date"})

    def transform_crossref_to_zotero_df(self, df):
        df = df.copy()
        def extract_issns(row):
            if not isinstance(row, list):
                return pd.Series([None, None])
            out = {'print': None, 'electronic': None}
            for entry in row:
                if 'type' in entry and 'value' in entry:
                    out[entry['type']] = entry['value']
            return pd.Series([out['print'], out['electronic']])

        def extract_authors(authors):
            if not isinstance(authors, list):
                return []
            return [
                {
                    "firstName": a.get("given", ""),
                    "lastName": a.get("family", ""),
                    "creatorType": "author"
                }
                for a in authors if isinstance(a, dict)
            ]

        def to_datetime_safe(date_parts):
            if isinstance(date_parts, list):
                return pd.to_datetime("-".join(map(str, date_parts)), errors="coerce")
            return pd.NaT


        df["bookTitle"] = None
        df["publicationTitle"] = None
        df.loc[df["type"] == "book-chapter", "bookTitle"] = df.loc[df["type"] == "book-chapter", "container-title"].str[0]
        df.loc[df["type"] == "journal-article", "publicationTitle"] = df.loc[df["type"] == "journal-article", "container-title"].str[0]

        type_crossref_to_itemType = {
            "journal-article": "journalArticle",
            "book": "book",
            "book-chapter": "bookSection",
            "proceedings-article": "conferencePaper",
            "posted-content": "manuscript",
            "report": "report",
            "dataset": "dataset",
            "dissertation": "thesis"
        }

        df["title"] = df["title"].str[0]
        df["url"] = df["resource"].str.get("primary").str.get("URL")

        df['itemType'] = df['type'].map(lambda x: type_crossref_to_itemType.get(x, x))
        df["issued_date"] = df["issued"].str["date-parts"].str[0].apply(to_datetime_safe)
        df["date_published_print"] = df["published-print"].str["date-parts"].str[0].apply(to_datetime_safe)
        df["date_published_online"] = df["published-online"].str["date-parts"].str[0].apply(to_datetime_safe)
        df[["start_page", "end_page"]] = df["page"].str.split("-",expand=True)
        df[["ISSN_print", "ISSN_electronic"]] = df["issn-type"].apply(extract_issns) if "issn-type" in df else (None, None)
        df[["ISBN_print", "ISBN_electronic"]] = df["isbn-type"].apply(extract_issns) if "isbn-type" in df else (None, None)
        df["creators"] = df["author"].apply(extract_authors)
        df = df.map((lambda x: html.unescape(x) if isinstance(x, str) else x))

        df = df[[
            "DOI","title", "creators", "bookTitle", "publicationTitle",
            "volume", "issue", "start_page", "end_page",
            "issued_date", "date_published_print", "date_published_online",
            "ISSN_print", "ISSN_electronic","ISBN_print","ISBN_electronic", 
            "url", "abstract", "language", "itemType"
        ]].rename(columns={
            "DOI":"doi",
            "issued_date": "date",
            "abstract":"abstractNote"
        })
        return df
        
    def merge_openalex_df(self, df_zotero, df_openalex):
        merged_df = df_zotero.merge(
            df_openalex,
            on="doi",
            how="left",
            suffixes=("", "_openalex")
        )
        for col in merged_df.columns:
            if col.endswith("_openalex"):
                base_col = col.replace("_openalex", "")
                if base_col in merged_df.columns:
                    mask_use_openalex = merged_df[col].notna()
                    merged_df.loc[mask_use_openalex, base_col] = merged_df.loc[mask_use_openalex, col]
        merged_df.drop(columns=[col for col in merged_df.columns if col.endswith("_openalex")], inplace=True)
        return merged_df

    def merge_crossref_df(self, zotero_df, crossref_df):
        merged_df = zotero_df.merge(
            crossref_df,
            on="doi",
            how="left",
            suffixes=("", "_crossref")
        )

        preferred_crossref = {
            "title": "zotero",
            "creators": "zotero",
            "date": "crossref",
            "itemType": "zotero",
            "bookTitle": "zotero",
            "language": "zotero",
            "publicationTitle": "zotero",
            "pdf_url": "zotero"
        }

        for col in merged_df.columns:
            if col.endswith("_crossref"):
                base_col = col.replace("_crossref", "")
                if base_col in merged_df.columns:
                    use_crossref_when = (
                        merged_df[base_col].isna() & merged_df[col].notna()
                    ) | (
                        (preferred_crossref.get(base_col) == "crossref") & 
                        merged_df[col].notna()
                    )
                    merged_df.loc[use_crossref_when, base_col] = merged_df.loc[use_crossref_when, col]

        merged_df.drop(columns=[col for col in merged_df.columns if col.endswith("_crossref")], inplace=True)
        return merged_df
    
    def make_curl_request(self, url, headers=None):
        """Make a curl request to the specified URL with optional headers."""
        request_headers = headers or self.headers
        return curl_requests.get(url, headers=request_headers)
    
    def enrich_with_jstor(self, df):
        """
        Enrich metadata with JSTOR API data.
        
        Args:
            df: DataFrame containing cleaned Zotero metadata
            
        Returns:
            DataFrame with JSTOR-enriched metadata
        """
        self.logger.info("Starting JSTOR enrichment")
        
        def convert_jstor_df_to_main_format(jstor_df):
            jstor_df = jstor_df.copy()

            jstor_df['abstractNote'] = jstor_df['sections'].apply(
                lambda sections: ' '.join(
                    p for sec in sections if sec.get('heading') == 'Abstract' for p in sec.get('paragraphs', [])
                ) if isinstance(sections, list) else None
            )

            jstor_df[['volume', 'issue']] = jstor_df['contentSource'].str.extract(r'Vol\. (\d+), No\. ([\d/]+)', expand=True)
            jstor_df['doi'] = jstor_df['contentShortenedDoi'].apply(lambda x: f"10.2307/{x}" if isinstance(x, str) else None)
            jstor_df['date'] = pd.to_datetime(jstor_df['contentYear'], format='%Y', errors='coerce')

            def split_name(name):
                parts = name.strip().split()
                return {
                    'firstName': ' '.join(parts[:-1]),
                    'lastName': parts[-1],
                    'creatorType': 'author'
                }

            jstor_df['creators'] = jstor_df['contentAuthors'].apply(
                lambda names: [split_name(n) for n in names if isinstance(n, str)] if isinstance(names, list) else []
            )

            # Assemble final columns
            return jstor_df[[
                'abstractNote',
                'creators',
                'contentJournalName',
                'date',
                'contentPublisherName',
                'doi',
                'contentIssn',
                'contentPageRange',
                'contentPageCount',
                'volume',
                'issue',
                'jstorId'
            ]].rename(columns={
                'contentJournalName': 'publicationTitle',
                'contentPublisherName': 'publisher',
                'contentIssn': 'ISSN',
                'contentPageRange': 'pages',
                'contentPageCount': 'numPages'
            })
        
        df = df.copy()
        df['jstorId'] = df['link'].where(df['domain'] == 'jstor.org').str.extract(r'/stable/(\d+)$')[0]

        f = df[(df['domain'] == 'jstor.org') & (df['doi'].isna()) & (df['jstorId'].notna())].copy()
        if f.empty:
            self.logger.info("No JSTOR articles found for enrichment")
            return df.drop(columns=['jstorId'])
            
        self.logger.info(f"Found {len(f)} JSTOR articles to enrich")
        urls = list("https://www.jstor.org/access-delivery-service/get-turnaway-data/" + f['jstorId'])

        with ThreadPoolExecutor(max_workers=min(len(urls), 10)) as executor:
            results = list(executor.map(self.make_curl_request, urls))

        rows = f.to_dict(orient='records')
        df_jstor = pd.DataFrame([{**result.json()['contentData'], **result.json().get('appendixData', {}), 'jstorId': row['jstorId']} for row, result in zip(rows, results)])
        df_jstor = convert_jstor_df_to_main_format(df_jstor)
        df = df.merge(df_jstor, on='jstorId', how='left', suffixes=('', '_new'))

        # Count enriched rows
        enriched_count = 0
        for col in ['abstractNote', 'creators', 'publicationTitle', 'date', 'publisher', 'doi', 'ISSN', 'pages', 'numPages', 'volume', 'issue']:
            new_col = f"{col}_new"
            if new_col in df.columns:
                # Count rows where we're using the new value
                col_enriched = df[new_col].notna() & (df[col].isna() | (df[col] != df[new_col]))
                if col_enriched.any():
                    enriched_count += col_enriched.sum()
                df[col] = df[new_col].where(df[new_col].notna(), df[col])
                df.drop(columns=new_col, inplace=True)
        
        self.enrichment_stats['jstor'] = enriched_count
        self.logger.info(f"JSTOR enrichment complete. Enriched {enriched_count} data points across {len(f)} articles")
        
        return df.drop(columns=['jstorId'])
    
    def enrich_with_ssrn(self, df):
        """
        Enrich metadata with SSRN API data.
        
        Args:
            df: DataFrame containing cleaned Zotero metadata
            
        Returns:
            DataFrame with SSRN-enriched metadata
        """
        self.logger.info("Starting SSRN enrichment")
        
        df = df.copy()
        f = df[df['domain'] == 'papers.ssrn.com'].copy()
        if f.empty:
            self.logger.info("No SSRN papers found for enrichment")
            return df
            
        self.logger.info(f"Found {len(f)} SSRN papers to enrich")
        f['paperId'] = f['link'].str.extract(r"abstract[_]?id=(\d+)")[0]
        urls = list("https://api.ssrn.com/papers/v1/papers/" + f['paperId'])

        with ThreadPoolExecutor(max_workers=min(len(urls), 10)) as executor:
            results = list(executor.map(lambda url: self.make_curl_request(url, headers=self.headers), urls))

        df_ssrn = pd.json_normalize([res.json() for res in results])
        if df_ssrn.empty:
            self.logger.warning("SSRN API returned no results")
            return df
            
        df_ssrn['paperId'] = [paperId for paperId in f['paperId']]
        df_ssrn['publicationTitle'] = df_ssrn['publicationDetails'].apply(lambda lst: lst[0].get('journalName') if isinstance(lst, list) and lst and lst[0].get('journalName') else None)
        
        df_ssrn = df_ssrn[[
            'paperId',
            'abstract',
            'keywords',
            'paperDate',
            'publicationTitle',
        ]].rename(columns={
            'abstract': 'abstractNote',
            'keywords': 'tags',
            'paperDate': 'date',
            'paperStatus': 'status',
        })
        df_ssrn['date'] = pd.to_datetime(df_ssrn['date'], errors='coerce')
        df['paperId'] = df['link'].where(df['domain'] == 'papers.ssrn.com').str.extract(r"abstract[_]?id=(\d+)")[0]
        df = df.merge(df_ssrn, on='paperId', how='left', suffixes=("","_new"))
        
        # Count enriched rows
        enriched_count = 0
        for col in ['abstractNote', 'tags', 'publicationTitle', 'date']:
            new_col = f"{col}_new"
            if new_col in df.columns:
                # Count rows where we're using the new value
                col_enriched = df[new_col].notna() & (df[col].isna() | (df[col] != df[new_col]))
                if col_enriched.any():
                    enriched_count += col_enriched.sum()
                df[col] = df[new_col].where(df[new_col].notna(), df[col])
                df.drop(columns=new_col, inplace=True)
        
        self.enrichment_stats['ssrn'] = enriched_count
        self.logger.info(f"SSRN enrichment complete. Enriched {enriched_count} data points across {len(f)} papers")
                
        return df.drop(columns=['paperId'])
    
    async def enrich_with_apis(self, df):
        """
        Enrich metadata using CrossRef and OpenAlex APIs.
        
        Args:
            df: DataFrame containing cleaned Zotero metadata
            
        Returns:
            DataFrame with API-enriched metadata
        """
        self.logger.info("Starting API enrichment (CrossRef and OpenAlex)")
        
        # Filter for rows with DOIs
        dois = df['doi'].dropna().unique().tolist()
        
        if not dois:
            self.logger.info("No DOIs found for API enrichment")
            return df
            
        self.logger.info(f"Found {len(dois)} unique DOIs for API enrichment")
        
        # Fetch data from both APIs
        self.logger.info("Fetching data from OpenAlex API")
        openalex_data = await self.fetch_all(dois, catalog="openalex")
        self.logger.info(f"Retrieved {len(openalex_data)} records from OpenAlex")
        
        self.logger.info("Fetching data from CrossRef API")
        crossref_data = await self.fetch_all(dois, catalog="crossref")
        self.logger.info(f"Retrieved {len(crossref_data)} records from CrossRef")
        
        # Transform to Zotero format and merge
        df_original = df.copy()
        
        if openalex_data:
            df_openalex = pd.DataFrame(openalex_data)
            df_openalex = self.transform_openalex_to_zotero_df(df_openalex)
            df = self.merge_openalex_df(df, df_openalex)
            
            # Count enriched fields from OpenAlex
            col_enrichment_counts = {}
            for col in df_original.columns:
                if col not in df.columns:
                    continue
                original = df_original[col].reindex(df.index)
                enriched = df[col]
                added = original.isna() & enriched.notna()
                col_enrichment_counts[col] = int(added.sum())

            self.enrichment_stats['openalex_columnwise'] = col_enrichment_counts
            self.enrichment_stats['openalex'] = sum(col_enrichment_counts.values())
            self.logger.info("OpenAlex per-column enrichment:")
            for col, count in col_enrichment_counts.items():
                self.logger.info(f"  {col}: {count}")



            
        if crossref_data:
            df_original = df.copy()  # Save state before CrossRef enrichment
            df_crossref = pd.DataFrame(crossref_data)
            df_crossref = self.transform_crossref_to_zotero_df(df_crossref)
            df = self.merge_crossref_df(df, df_crossref)
            
            # Count enriched fields from CrossRef
            col_enrichment_counts = {}
            for col in df_original.columns:
                if col not in df.columns:
                    continue
                original = df_original[col].reindex(df.index)
                enriched = df[col]
                added = original.isna() & enriched.notna()
                col_enrichment_counts[col] = int(added.sum())

            self.enrichment_stats['crossref_columnwise'] = col_enrichment_counts
            self.enrichment_stats['crossref'] = sum(col_enrichment_counts.values())
            self.logger.info("CrossRef per-column enrichment:")
            for col, count in col_enrichment_counts.items():
                self.logger.info(f"  {col}: {count}")

        return df
    
    async def enrich_metadata(self, df):
        """
        Main method to enrich metadata using all available sources.
        
        Args:
            df: DataFrame containing cleaned Zotero metadata
            
        Returns:
            Enriched DataFrame with additional metadata from all sources
        """
        self.logger.info(f"Starting metadata enrichment for {len(df)} records")
        self.enrichment_stats = {
            'jstor': 0,
            'ssrn': 0,
            'openalex': 0,
            'crossref': 0
        }
        df = self.enrich_with_jstor(df)
        df = self.enrich_with_ssrn(df)
        df = await self.enrich_with_apis(df)
    
        return df
