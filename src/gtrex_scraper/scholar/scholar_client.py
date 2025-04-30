"""scholar_client.py"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import httpx
from fake_useragent import UserAgent
from tenacity import (
    RetryError,
    retry,
    stop_after_attempt,
    wait_fixed,
)

from gtrex_scraper.utils import setup_logger
from gtrex_scraper.utils.utils import get_oxylabs_proxy

from .scholar_models import ScholarPageResponse

if TYPE_CHECKING:
    from .scholar_models import ScholarQuery


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class ScholarFetchError(Exception):
    """Base class for fetch‑layer failures."""


class ScholarFetchTimeout(ScholarFetchError):
    """Raised when a request times out."""


class ScholarFetchBlocked(ScholarFetchError):
    """Raised when Google Scholar serves a CAPTCHA or unusual‑traffic page."""


# ---------------------------------------------------------------------------
# Client implementation
# ---------------------------------------------------------------------------

class ScholarClient:
    """Concurrent, retry‑aware fetcher for Google Scholar result pages."""

    CAPTCHA_MARKERS: tuple[str, ...] = (
        "unusual traffic",
        "recaptcha",
        "Our systems have detected",
        "gs_captcha_c",  # NEW: explicit CAPTCHA div marker
    )

    # Initialise a global UA generator once – avoids hitting the remote
    # database on every call and is thread‑safe according to the lib's docs.
    _ua = UserAgent()

    def __init__(
        self,
        *,
        use_proxy: bool = True,
        concurrency: int = 10,
        timeout: float = 15.0,
        max_retries: int = 3,
    ) -> None:
        self.use_proxy = use_proxy
        self.concurrency = concurrency
        self.timeout = timeout
        self.max_retries = max_retries

        self.logger = setup_logger(__name__)
        self._sem = asyncio.Semaphore(concurrency)
        if self.use_proxy:
            self.proxy = get_oxylabs_proxy()['http']['http']
        else:
            self.proxy = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def execute_query(self, query: ScholarQuery,  progress_callback=None) -> list[ScholarPageResponse]:
        page_urls = query.page_urls()

        async def fetch(page_num: int, url: str) -> ScholarPageResponse:
            html = await self._fetch_with_sem(url)
            if progress_callback:
                progress_callback(1)
            return ScholarPageResponse(
                html=html,
                url=url,
                page_number=page_num,
                query=query,
            )

        tasks = [asyncio.create_task(fetch(i, u)) for i, u in enumerate(page_urls)]
        return await asyncio.gather(*tasks)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_with_sem(self, url: str) -> str:
        async with self._sem:
            return await self._fetch_page(url)

    async def _fetch_page(self, url: str) -> str:

        @retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_fixed(1),
            reraise=True,
        )
        async def _do() -> str:
            try:
                async with httpx.AsyncClient(
                    proxy=self.proxy,
                    timeout=self.timeout,
                    follow_redirects=True,
                    headers={
                        "User-Agent": self._ua.random,
                        "Connection": "close",
                    },
                ) as client:
                    resp = await client.get(url)
            except (httpx.ConnectTimeout, httpx.ReadTimeout):
                raise ScholarFetchTimeout from None
            except httpx.TransportError as e:
                raise ScholarFetchError(str(e)) from None

            html = resp.text
            if any(marker in html for marker in self.CAPTCHA_MARKERS) or resp.status_code == 429:
                raise ScholarFetchBlocked("Blocked by Google Scholar")
            return html

        try:
            return await _do()
        except RetryError as e:
            raise e.last_attempt.exception()  # type: ignore[misc]
