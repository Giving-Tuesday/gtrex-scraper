"""sscholar_service.py"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from gtrex_scraper.scholar.scholar_models import ScholarQuery
from gtrex_scraper.utils import PROJECT_DIR, setup_logger

from ..scholar.scholar_cache import QueryCache
from ..scholar.scholar_utils import ResultParser
from .scholar_client import (
    ScholarClient,
    ScholarFetchBlocked,
    ScholarFetchError,
    ScholarFetchTimeout,
)

if TYPE_CHECKING:

    from .scholar_models import ResultCollection

__all__ = ["ScholarService"]


class ScholarService:
    """High -level façade that orchestrates fetch → parse → cache."""

    DEFAULT_CONCURRENCY = 10
    DEFAULT_MAX_RETRIES = 3

    def __init__(
        self,
        *,
        concurrency: int = DEFAULT_CONCURRENCY,
        max_retries: int = DEFAULT_MAX_RETRIES,
        use_proxy: bool = True,
        cache_ttl_days: int = 30,
        export_dir: Path | str | None = None,
    ) -> None:
        self.logger = setup_logger(name=__name__)
        self.client = ScholarClient(concurrency=concurrency, max_retries=max_retries, use_proxy=use_proxy)
        self.parser = ResultParser()
        self.cache = QueryCache(ttl_days=cache_ttl_days)
        self.export_dir = Path(export_dir) if export_dir else PROJECT_DIR / "documents"

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------

    async def search(
            self,
            query: str,
            type: str = "search",
            max_results: int = 1000
    ) -> ResultCollection:
        """Run a *single* Scholar query end -to -end.
        This is the main entry point for running a query.  It takes a
        query string and optional parameters, and returns a
        ResultCollection object containing the results.  The
        `ScholarService` orchestrates the entire process: it handles
        caching, fetching, parsing, and persistence of results.  It
        **never** returns partial data: if the fetch is blocked or
        times out, the corresponding exception bubbles up so the caller
        can decide what to do.
        Args:
                query: The search query string
                type: Type of search, either "search" or "cluster"
                max_results: Maximum number of results to fetch (default: 1000)
                params: Additional query parameters (optional)
        """
        
        query = ScholarQuery(
            query=query,
            type=type,
            max_results=max_results
        )

        qid = str(uuid4())
        log_extra = {"qid": qid, "q": query.query}
        self.logger.info("Starting query", extra=log_extra)

        # 1. Cache check ---------------------------------------------------
        if (cached := self.cache.get(query)) is not None:
            self.logger.info("Cache hit  -returning stored results", extra=log_extra)
            return cached

        # 2. Fetch ---------------------------------------------------------
        try:

            from tqdm.auto import tqdm
    
            page_urls = query.page_urls()
            total_pages = len(page_urls)
        
            pbar = tqdm(total=total_pages, desc="Fetching Scholar results", unit="page")
            def update_progress(n):
                pbar.update(n)
    
            raw_pages = await self.client.execute_query(query, progress_callback=update_progress)
            
            # Close progress bar
            pbar.close()

        except ScholarFetchBlocked as e:
            self.logger.error("Blocked by Google", extra=log_extra)
            raise e
        except ScholarFetchTimeout as e:
            self.logger.error("Network timeout", extra=log_extra)
            raise e
        except ScholarFetchError as e:
            self.logger.exception("Unexpected fetch error", extra=log_extra)
            raise e

        # 3. Parse ---------------------------------------------------------
        results = self.parser.parse_responses(raw_pages)

        # 4. Cache & persist ----------------------------------------------
        self.cache.set(query, results)

        # Optional CSV export (same path logic as your legacy code)
        # Path: <export_dir>/<sanitized_query>/<timestamp>.csv
        path = self.export_dir / query.filepath
        path.parent.mkdir(parents=True, exist_ok=True)
        results.to_dataframe().to_csv(path, index=False)
        self.logger.info(f"Saved CSV → {path}", extra=log_extra)

        return results