"""
scholar_models.py

Contains data models for the Google Scholar Fetcher module.
"""

from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import pandas as pd

from gtrex_scraper.utils.utils import is_empty_or_nan


@dataclass
class ScholarQuery:
    """Unified query model for Google Scholar searches."""
    search_term: str | None = None
    cluster_id: str | None = None
    max_results: int = 1000
    params: dict[str, str] = field(default_factory=dict)
    
    @property
    def is_search(self) -> bool:
        """Check if this is a search query."""
        return self.search_term is not None
    
    @property
    def is_cluster(self) -> bool:
        """Check if this is a cluster query."""
        return self.cluster_id is not None
    
    def to_url(self) -> str:
        """Convert query to a Google Scholar URL."""
        base_url = 'https://scholar.google.com/scholar'
        if self.is_search:
            url = f"{base_url}?q={self.search_term}&hl=en&as_sdt=0,5&num={self.max_results}"
        elif self.is_cluster:
            url = f"{base_url}?cluster={self.cluster_id}&hl=en&as_sdt=0,5&num={self.max_results}"
        else:
            raise ValueError("Either search_term or cluster_id must be provided")
            
        # Add any additional parameters
        for key, value in self.params.items():
            url += f"&{key}={value}"
            
        return url
    
    @classmethod
    def from_url(cls, url: str) -> 'ScholarQuery':
        """Create a query from a Google Scholar URL."""
        parsed_url = urlparse(url)
        params = parse_qs(parsed_url.query)
        
        # Extract key parameters
        search_term = params.get('q', [None])[0]
        cluster_id = params.get('cluster', [None])[0]
        max_results = int(params.get('num', ['100'])[0])
        
        # Create additional params dict excluding the main params
        additional_params = {
            k: v[0] for k, v in params.items()
            if k not in ['q', 'cluster', 'num'] and v
        }
        
        return cls(
            search_term=search_term,
            cluster_id=cluster_id,
            max_results=max_results,
            params=additional_params
        )


@dataclass
class ScholarPageResponse:
    """Response from a page of Google Scholar search results."""
    html: str
    url: str
    page_number: int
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
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ScholarResult':
        """Create a result from a dictionary."""
        # Extract known fields
        result = cls(
            id=data.get('id', ''),
            title=data.get('title', ''),
            url=data.get('url', None),
            authors_source=data.get('authors_source', None),
            description=data.get('description', None),
            pdf_url=data.get('pdf_url', None),
            cached_url=data.get('cached_url', None),
            domain=data.get('domain', None),
            doi=data.get('doi', None),
            cited_by_url=data.get('cited_by_url', None),
            alternative_url=data.get('alternative_url', None),
        )
        
        # Handle cited_by special case
        if 'cited_by' in data:
            try:
                result.cited_by_count = int(data['cited_by'].replace('Cited by ', ''))
            except (ValueError, AttributeError):
                result.cited_by_count = None
        
        # Extract year from authors_source if possible
        if result.authors_source:
            import re
            year_match = re.search(r'(\d{4})', result.authors_source)
            if year_match:
                result.year = int(year_match.group(1))
        
        return result


@dataclass
class ResultCollection:
    """Collection of ScholarResults with export capabilities."""
    results: list[ScholarResult] = field(default_factory=list)
    query: ScholarQuery | None = None
    total_results: int | None = None
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to a pandas DataFrame."""
        # Convert results to dicts then to DataFrame
        result_dicts = [vars(result) for result in self.results]
        df = pd.DataFrame(result_dicts)
        
        return df
    
    def to_csv(self, filename: str) -> str:
        """Export results to a CSV file."""
        df = self.to_dataframe()
        df.to_csv(filename, index=False)
        return filename
    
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
    
