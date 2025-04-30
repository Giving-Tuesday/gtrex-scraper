from __future__ import annotations

import mimetypes
from collections.abc import Mapping
from datetime import datetime
from functools import cached_property
from typing import Any, Protocol

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, model_validator


class FetchLike(Protocol):
    headers: Mapping[str, str] | None
    status_code: int | None
    url: str | None
    content: bytes | None
    text: str | None
    request: Any | None


def _extract_core(resp: FetchLike | None) -> dict[str, Any]:
    """Extract core response attributes from various response types."""
    if resp is None:
        return {
            "headers": {},
            "status_code": None,
            "url": "",
            "headers_sent": None,
            "content": None,
            "text": None,
        }
        
    req = getattr(resp, "request", None)
    return {
        "headers": dict(getattr(resp, "headers", {}) or {}),
        "status_code": getattr(resp, "status_code", None) or getattr(resp, "status", None),
        "url": str(getattr(req, "url", "") or getattr(resp, "url", "") or ""),
        "headers_sent": dict(req.headers) if req and hasattr(req, "headers") else None,
        "content": getattr(resp, "content", None),
        "text": getattr(resp, "text", None),
    }


def _deduce_type(
    headers: Mapping[str, str],
    url: str,
    body: bytes | None,
    txt: str | None,
    explicit_content_type: str | None = None,
) -> str:
    """Deduce content type from headers, URL, or content."""
    # If explicit content type is provided, use it
    if explicit_content_type:
        return explicit_content_type
    ctype = headers.get("content-type", "") or headers.get("Content-Type", "")
    if ctype:
        return ctype.split(";", 1)[0]
    if body:
        try:
            import magic  # type: ignore

            return magic.from_buffer(body, mime=True)
        except Exception:
            pass
    if url:
        guess, _ = mimetypes.guess_type(url)
        if guess:
            return guess
    if txt is not None:
        return "text/plain"
    return "application/octet-stream"


class FetcherResponse(BaseModel):
    # Content
    content_type: str
    content: bytes | None = None
    text: str | None = None

    # Request
    url: str
    proxy_used: bool = False
    headers_sent: dict[str, str] | None = None

    # Response
    status_code: int | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    final_url: str | None = None

    # Errors
    error: str = ""
    error_type: str | None = None
    errors: list[dict[str, str]] = Field(default_factory=list)

    # Metadata
    article_metadata: dict[str, Any] = Field(default_factory=dict)
    source: str
    fetch_time: datetime = Field(default_factory=datetime.now)
    fetcher_specific: dict[str, Any] = Field(default_factory=dict)

    model_config = {
        "validate_assignment": False,
        "frozen": True,
        "arbitrary_types_allowed": True,
    }

    @classmethod
    def from_fetcher(
        cls,
        raw: FetchLike | None = None,
        *,
        article_metadata: dict[str, Any],
        source: str,
        proxy_used: bool = False,
        fetcher_specific: dict[str, Any] | None = None,
        error: Exception | None = None,
        # Additional explicit parameters that can override extracted values
        content: bytes | None = None,
        text: str | None = None,
        content_type: str | None = None,
        url: str | None = None,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
        headers_sent: dict[str, str] | None = None,
        final_url: str | None = None,
        errors: list[dict[str, str]] | None = None,
    ) -> FetcherResponse:
        """
        Create a FetcherResponse from various sources.
        
        Args:
            raw: Raw response object (can be httpx.Response, playwright.Response, etc.)
            article_metadata: Metadata about the article being fetched
            source: Name of the fetcher that created this response
            proxy_used: Whether a proxy was used for this request
            fetcher_specific: Additional fetcher-specific data
            error: Exception that occurred during fetching, if any
            content: Explicit content bytes (overrides raw.content if provided)
            text: Explicit text content (overrides raw.text if provided)
            content_type: Explicit content type (overrides deduced type if provided)
            url: Explicit URL (overrides raw.url if provided)
            status_code: Explicit status code (overrides raw.status_code if provided)
            headers: Explicit response headers (overrides raw.headers if provided)
            headers_sent: Explicit request headers (overrides raw.request.headers if provided)
            final_url: Explicit final URL after redirects (overrides raw.url if provided)
            errors: Explicit list of errors (overrides error if provided)
            
        Returns:
            FetcherResponse: Standardized response object
        """
        # Extract core data from raw response if provided
        core = _extract_core(raw)
        
        # Override with explicit parameters if provided
        if content is not None:
            core["content"] = content
        if text is not None:
            core["text"] = text
        if url is not None:
            core["url"] = url
        if status_code is not None:
            core["status_code"] = status_code
        if headers is not None:
            core["headers"] = headers
        if headers_sent is not None:
            core["headers_sent"] = headers_sent
            
        # Determine final URL
        final_url_value = final_url or core["url"]
        
        # Process errors
        error_str = str(error) if error else ""
        error_type_str = type(error).__name__ if error else None
        
        # Create errors list
        errors_list = []
        if errors:
            errors_list = errors
        elif error:
            errors_list = [{error_type_str or "Error": error_str}]
            
        return cls(
            content_type=_deduce_type(
                core["headers"], 
                core["url"], 
                core["content"], 
                core["text"],
                content_type
            ),
            content=core["content"],
            text=core["text"],
            url=core["url"],
            proxy_used=proxy_used,
            headers_sent=core["headers_sent"],
            status_code=core["status_code"],
            headers=core["headers"],
            final_url=final_url_value,
            error=error_str,
            error_type=error_type_str,
            errors=errors_list,
            article_metadata=article_metadata,
            source=source,
            fetcher_specific=fetcher_specific or {},
        )

    @cached_property
    def soup(self) -> BeautifulSoup | None:
        if self.content_type.startswith("text/html") and self.text:
            return BeautifulSoup(self.text, "lxml")
        return None


class ExtractorResponse(BaseModel):
    """Standardized response from extractors."""
    
    metadata: dict[str, Any] = Field(default_factory=dict, description="Extracted metadata fields")
    source: str = Field(..., description="Extractor source identifier (e.g., 'MetatagExtractor')")
    priority: int = Field(..., description="Priority level of this extraction (lower is higher priority)")
    field_priorities: dict[str, int] = Field(default=None, description="Priority level for each field")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence in the extraction (0.0-1.0)")
    errors: list[dict[str, str]] = Field(default_factory=list, description="Error dictionaries with type as key and message as value")
    extraction_time: datetime = Field(default_factory=datetime.now, description="When extraction occurred")

    @model_validator(mode="after")
    def set_field_priorities(self):
        if self.field_priorities is None:
            self.field_priorities = {k: self.priority for k in self.metadata}
        return self


class EnricherResponse(BaseModel):
    """Standardized response from enrichers."""
    
    metadata: dict[str, Any] = Field(default_factory=dict, description="Enriched metadata fields")
    source: str = Field(..., description="Enricher source identifier (e.g., 'CrossrefEnricher')")
    priority: int = Field(..., description="Priority level of this enrichment (lower is higher priority)")
    field_priorities: dict[str, int] = Field(default=None, description="Priority level for each field")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence in the enrichment (0.0-1.0)")
    errors: list[dict[str, str]] = Field(default_factory=list, description="Error dictionaries with type as key and message as value")
    enrichment_time: datetime = Field(default_factory=datetime.now, description="When enrichment occurred")
    
    @model_validator(mode="after")
    def set_field_priorities(self):
        if self.field_priorities is None:
            self.field_priorities = {k: self.priority for k in self.metadata}
        return self


class MetadataContribution(BaseModel):
    """Represents a contribution to metadata from either an extractor or enricher."""
    
    source: str = Field(..., description="Name of the extractor/enricher")
    is_enricher: bool = Field(..., description="Flag to distinguish between extractors and enrichers")
    metadata: dict[str, Any] = Field(default_factory=dict, description="The metadata this source contributed")
    priority: int = Field(..., description="Priority of this source")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence of this source")
    timestamp: datetime = Field(..., description="When this contribution was made")
    errors: list[dict[str, str]] = Field(default_factory=list, description="Error dictionaries with type as key and message as value")
    

class MergedMetadataResponse(BaseModel):
    """Represents the merged result of multiple extractors and/or enrichers."""
    
    metadata: dict[str, Any] = Field(default_factory=dict, description="The final merged metadata")
    contributions: list[MetadataContribution] = Field(default_factory=list, description="All contributions from extractors/enrichers")
    field_sources: dict[str, str] = Field(default_factory=dict, description="Which source each field came from")
    field_priorities: dict[str, int] = Field(default_factory=dict, description="Priority of each field")
    timestamp: datetime = Field(default_factory=datetime.now, description="When the merge occurred")
    
    @property
    def extractor_sources(self) -> list[str]:
        """List of all extractor sources that contributed."""
        return [c.source for c in self.contributions if not c.is_enricher]
        
    @property
    def enricher_sources(self) -> list[str]:
        """List of all enricher sources that contributed."""
        return [c.source for c in self.contributions if c.is_enricher]
    
    @property
    def all_errors(self) -> dict[str, list[dict[str, str]]]:
        """Dictionary of all errors by source."""
        return {c.source: c.errors for c in self.contributions if c.errors}
    
    @property
    def has_errors(self) -> bool:
        """Check if any contributors reported errors."""
        return any(c.errors for c in self.contributions)
