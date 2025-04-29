"""
scholar_models.py

Contains data models for the Google Scholar Fetcher module.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
from sanitize_filename import sanitize

from gtrex_scraper.utils import DOCUMENTS_DIR, is_empty_or_nan


@dataclass
class ScholarQuery:
    """Unified query model for Google Scholar searches."""
    query: str
    type: str
    max_results: int = 1000
    params: dict[str, str] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    filename: str = field(init=False)
    output_dir: Path = field(init=False)
    filepath: Path = field(init=False)
    
    
    def __post_init__(self):
        self.filename = sanitize(self.query.replace(' ', '_'))
        self.output_dir = DOCUMENTS_DIR / self.filename
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.filepath = self.output_dir / f"{self.filename}_{int(self.timestamp.timestamp())}.csv"

    @property
    def is_search(self) -> bool:
        return self.type == 'search'
    
    @property
    def is_cluster(self) -> bool:
        return self.type == 'cluster'    
    
    def to_url(self) -> str:
        base_url = 'https://scholar.google.com/scholar'
        if self.is_search:
            url = f"{base_url}?q={self.query}&hl=en&as_sdt=0,5&num={self.max_results}"
        elif self.is_cluster:
            url = f"{base_url}?cluster={self.query}&hl=en&as_sdt=0,5&num={self.max_results}"
        else:
            raise ValueError("Type must be 'search' or 'cluster'")
        
        for key, value in self.params.items():
            url += f"&{key}={value}"
        
        return url

    def generate_pagination_params(self, total_results: int | None = None) -> list[tuple[dict[str, str], int]]:
        """Generate pagination params for this query, optionally limited by total results from scraping."""
        params_list = []
        
        effective_max = self.max_results
        if total_results is not None:
            effective_max = min(self.max_results, total_results)

        if self.is_search:
            effective_max = min(effective_max, 1000)  # Scholar caps search queries at 1000
        
        num_pages = (effective_max + 19) // 20
        num_pages = max(1, num_pages)

        for page_num in range(num_pages):
            start_index = page_num * 20
            if start_index >= effective_max:
                break

            results_per_page = 21

            page_params = {
                'hl': 'en',
                'as_sdt': '0,5',
                'num': str(results_per_page),
                'start': str(start_index)
            }

            if self.is_search:
                page_params['q'] = self.query
            else:
                page_params['cluster'] = self.query

            page_params.update(self.params)

            params_list.append((page_params, page_num))

        return params_list

    @classmethod
    def from_url(cls, url: str) -> 'ScholarQuery':
        parsed_url = urlparse(url)
        params = parse_qs(parsed_url.query)
        
        if 'q' in params:
            query = params['q'][0]
            type_ = 'search'
        elif 'cluster' in params:
            query = params['cluster'][0]
            type_ = 'cluster'
        else:
            raise ValueError("URL must contain either 'q' or 'cluster'")
        
        max_results = int(params.get('num', ['100'])[0])
        
        additional_params = {
            k: v[0] for k, v in params.items()
            if k not in ['q', 'cluster', 'num']
        }
        
        return cls(
            query=query,
            type=type_,
            max_results=max_results,
            params=additional_params
        )


@dataclass
class ScholarPageResponse:
    """Response from a page of Google Scholar search results."""
    html: str
    url: str
    page_number: int
    query: ScholarQuery
    success: bool = True
    error: str | None = None


@dataclass
class ScholarResult:
    """A single Google Scholar result with metadata."""
    id: str
    title: str
    url: str | None = None
    authors_source: str | None = None
    description: str | None = None
    cited_by_count: int | None = None
    cited_by_url: str | None = None
    pdf_url: str | None = None
    cached_url: str | None = None
    domain: str | None = None
    doi: str | None = None
    year: int | None = None
    alternative_url: str | None = None
    page_number: int | None = None
    query: str | None = None
    directory: str | None = None
    


@dataclass
class ResultCollection:
    """Collection of ScholarResults with export capabilities."""
    results: list = field(default_factory=list)
    query: ScholarQuery | None = None
    total_results: int | None = None
    timestamp: datetime = field(default_factory=datetime.now)        

    def __post_init__(self):
        if self.query:
            for result in self.results:
                result.query = self.query.query
                result.directory = str(self.query.output_dir)
        
        # Deduplicate based on id
        self.results = list({result.id: result for result in self.results}.values())

    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to a pandas DataFrame."""
        result_dicts = [vars(result) for result in self.results]
        return pd.DataFrame(result_dicts)

    def to_csv(self) -> str:
        """Export results to a CSV file."""
        df = self.to_dataframe()
        df.to_csv(self.query.filepath, index=False)
        return self.query.filepath.relative_to(DOCUMENTS_DIR)
    
    def to_metadata_service_format(self) -> list[dict]:
        """
        Convert the collection to the format expected by MetadataService.
        
        Returns:
            List of article info dictionaries compatible with MetadataService.process_batch
            Format: [{'url': '...', 'domain': '...', 'id': '...'}, ...]
        """
        article_infos = []
        
        for result in self.results:
            # Only include results with a valid URL
            if is_empty_or_nan(result.url):
                continue
                
            article_info = {
                'id': result.id,
                'query': result.query,
                "directory": result.directory,
                'url': result.url,
                'domain': result.domain or '',
                'title': result.title,
                'scholar_data': {
                    'authors_source': result.authors_source,
                    'description': result.description,
                    'year': result.year,
                    'cited_by_count': result.cited_by_count,
                    'cited_by_url': result.cited_by_url,
                    'doi': result.doi,
                    'pdf_url': result.pdf_url
                }
            }
            
            article_infos.append(article_info)
            
        return article_infos
    
    def filter(self, **kwargs) -> 'ResultCollection':
        """Filter results based on attributes."""
        filtered_results = []
        
        for result in self.results:
            match = True
            for key, value in kwargs.items():
                # Handle special filters like year__gte
                if '__' in key:
                    field, op = key.split('__')
                    if not hasattr(result, field):
                        match = False
                        break
                        
                    field_value = getattr(result, field)
                    if field_value is None:
                        match = False
                        break
                        
                    if op == 'gte':
                        match = field_value >= value
                    elif op == 'lte':
                        match = field_value <= value
                    elif op == 'contains':
                        match = value in str(field_value)
                    else:
                        match = False
                else:
                    # Simple equality check
                    if not hasattr(result, key) or getattr(result, key) != value:
                        match = False
                        break
                        
            if match:
                filtered_results.append(result)
                
        return ResultCollection(
            results=filtered_results,
            query=self.query,
            total_results=len(filtered_results),
            timestamp=self.timestamp
        )
    
