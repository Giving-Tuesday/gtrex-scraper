"""
scholar_models.py

Contains data models for the Google Scholar Fetcher module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sanitize_filename import sanitize

from gtrex_scraper.utils import DOCUMENTS_DIR, is_empty_or_nan

# ---------------------------------------------------------------------------
# ScholarQuery
# ---------------------------------------------------------------------------

class ScholarQuery(BaseModel):
    """Unified query model for Google Scholar searches."""

    query: str
    type: str  # "search" or "cluster"
    max_results: int = 1000
    total_results: int | None = None
    params: dict[str, str] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)

    # Computed / convenience attributes (populated in validator)
    filename: str | None = None
    output_dir: Path | None = None
    filepath: Path | None = None
    urls: list[str] = []

    model_config = ConfigDict(extra="allow")  # ignore unknown keys

    # -------------------- Helpers -------------------- #

    @property
    def is_search(self) -> bool:  # keep legacy API
        return self.type == "search"

    @property
    def is_cluster(self) -> bool:
        return self.type == "cluster"

    # -------------------- URL helpers -------------------- #

    def to_url(self) -> str:
        base_url = "https://scholar.google.com/scholar"
        if self.is_search:
            url = f"{base_url}?q={self.query}&hl=en&as_sdt=0,5&num={self.max_results}"
        elif self.is_cluster:
            url = f"{base_url}?cluster={self.query}&hl=en&as_sdt=0,5&num={self.max_results}"
        else:
            raise ValueError("Type must be 'search' or 'cluster'")

        for key, value in self.params.items():
            url += f"&{key}={value}"
        return url

    def _generate_pagination_params(
        self, total_results: int | None = None
    ) -> list[tuple[dict[str, str], int]]:
        """Return a list of (params, page_number) for all pages required."""
        params_list: list[tuple[dict[str, str], int]] = []

        effective_max = self.max_results
        if total_results is not None:
            effective_max = min(self.max_results, total_results)
            self.total_results = total_results

        if self.is_search:
            effective_max = min(effective_max, 1000)  # hard cap from Google Scholar

        num_pages = max(1, (effective_max + 19) // 20)
        for page_num in range(num_pages):
            start_index = page_num * 20
            if start_index >= effective_max:
                break

            page_params: dict[str, str] = {
                "hl": "en",
                "as_sdt": "0,5",
                "num": "21",  # request 21 so that the first 20 are usable
                "start": str(start_index),
            }
            if self.is_search:
                page_params["q"] = self.query
            else:
                page_params["cluster"] = self.query
            page_params.update(self.params)
            params_list.append((page_params, page_num))
        return params_list

    def page_urls(self) -> list[str]:
        base = "https://scholar.google.com/scholar"
        self.urls = [f"{base}?" + urlencode(p)
            for p, _ in self._generate_pagination_params()
        ]
        return self.urls

    # -------------------- Alternate constructors -------------------- #

    @classmethod
    def from_url(cls, url: str) -> ScholarQuery:
        from urllib.parse import parse_qs, urlparse

        parsed = urlparse(url)
        qs = parse_qs(parsed.query)

        if "q" in qs:
            q = qs["q"][0]
            t = "search"
        elif "cluster" in qs:
            q = qs["cluster"][0]
            t = "cluster"
        else:
            raise ValueError("URL must contain either 'q' or 'cluster'")

        max_results = int(qs.get("num", ["100"])[0])
        additional = {k: v[0] for k, v in qs.items() if k not in {"q", "cluster", "num"}}
        return cls(query=q, type=t, max_results=max_results, params=additional)

    # -------------------- Validators -------------------- #

    @model_validator(mode="after")
    def _populate_paths(self):  # noqa: D401 – not a docstring
        self.filename = sanitize(self.query.replace(" ", "_"))
        self.output_dir = DOCUMENTS_DIR / self.filename  # type: ignore[assignment]
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.filepath = self.output_dir / f"{self.filename}_{int(self.timestamp.timestamp())}.csv"  # type: ignore[assignment]
        return self


# ---------------------------------------------------------------------------
# ScholarResult
# ---------------------------------------------------------------------------

class ScholarResult(BaseModel):
    """Single Google Scholar search result."""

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

    model_config = ConfigDict(extra="allow")


# ---------------------------------------------------------------------------
# ResultCollection
# ---------------------------------------------------------------------------

class ResultCollection(BaseModel):
    """Collection wrapper around many :class:`ScholarResult` objects."""

    results: list[ScholarResult] = Field(default_factory=list)
    query: ScholarQuery | None = None
    total_results: int | None = None
    timestamp: datetime = Field(default_factory=datetime.now)

    model_config = ConfigDict(extra="allow")

    # -------------------- Post-processing -------------------- #

    @model_validator(mode="after")
    def _attach_query_and_dedup(self):  # noqa: D401 – not a docstring
        if self.query:
            for r in self.results:
                r.query = self.query.query
                r.directory = str(self.query.output_dir)
        # Deduplicate by *first* occurrence of each id
        unique: dict[str, ScholarResult] = {}
        for r in self.results:
            unique.setdefault(r.id, r)
        self.results = list(unique.values())  # type: ignore[assignment]
        return self

    # -------------------- Export helpers -------------------- #

    def to_dataframe(self) -> pd.DataFrame:
        """Return results as a *new* pandas DataFrame."""
        return pd.DataFrame([r.model_dump() for r in self.results])

    def to_csv(self) -> str:
        df = self.to_dataframe()
        if not self.query:
            raise ValueError("ResultCollection.query is required for to_csv()")
        df.to_csv(self.query.filepath, index=False)
        return str(self.query.filepath.relative_to(DOCUMENTS_DIR))

    # -------------------- Converters -------------------- #

    def to_metadata_service_format(self) -> list[dict]:
        """Convert to the dict format expected by *MetadataService*."""
        payload: list[dict] = []
        for r in self.results:
            if is_empty_or_nan(r.url):
                continue
            payload.append(
                {
                    "id": r.id,
                    "query": r.query,
                    "directory": r.directory,
                    "url": r.url,
                    "domain": r.domain or "",
                    "title": r.title,
                    "authors_source": r.authors_source,
                    "description": r.description,
                    "year": r.year,
                    "cited_by_count": r.cited_by_count,
                    "cited_by_url": r.cited_by_url,
                    "doi": r.doi,
                    "cached_url": r.cached_url,
                    "pdf_url": r.pdf_url,
                }
            )
        return payload

    # -------------------- Filtering -------------------- #

    def filter(self, **kwargs) -> ResultCollection:
        """Return a *new* collection filtered on attribute conditions.

        Supports field operations like `year__gte=2018`, `title__contains="DL"`,
        and simple equality checks.
        """
        filtered: list[ScholarResult] = []
        for r in self.results:
            ok = True
            for key, value in kwargs.items():
                if "__" in key:
                    field_name, op = key.split("__", 1)
                    if not hasattr(r, field_name):
                        ok = False
                        break
                    field_val = getattr(r, field_name)
                    if field_val is None:
                        ok = False
                        break
                    if op == "gte":
                        ok = field_val >= value
                    elif op == "lte":
                        ok = field_val <= value
                    elif op == "contains":
                        ok = value in str(field_val)
                    else:
                        ok = False
                else:
                    if not hasattr(r, key) or getattr(r, key) != value:
                        ok = False
                        break
            if ok:
                filtered.append(r)
        return ResultCollection(
            results=filtered,
            query=self.query,
            total_results=len(filtered),
            timestamp=self.timestamp,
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
