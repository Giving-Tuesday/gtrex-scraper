"""
http_fetcher.py

Fetches HTML or other text-based content via standard HTTP requests.
"""

import aiohttp

from .base_fetcher import BaseFetcher


class HttpFetcher(BaseFetcher):
    def can_fetch(self, article_info) -> bool:
        """
        By default, we can attempt to fetch most URLs with HTTP, so
        let's simply return True. If you have more advanced logic
        (e.g., skip PDF URLs), include it here.
        """
        url = article_info.get("url", "")
        return bool(url)

    async def fetch(self, url: str):
        """
        Use aiohttp to fetch the content at the specified URL.
        Returns the response text if successful, or an empty string on error.
        
        Args:
            url: The URL to fetch
            
        Returns:
            str: The fetched content as text, or empty string on failure
        """
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "Connection": "keep-alive",
                "Upgrade-Insecure-Requests": "1",
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=30) as resp:
                    if resp.status == 200:
                        content = await resp.text()
                        if content and len(content) > 500:  # Basic check for meaningful content
                            return content
                        else:
                            from ..utils.logging_setup import setup_logger
                            logger = setup_logger(name=__name__)
                            logger.warning(f"HttpFetcher: Got 200 response but content too short ({len(content) if content else 0} bytes)")
                    else:
                        from ..utils.logging_setup import setup_logger
                        logger = setup_logger(name=__name__)
                        logger.warning(f"HttpFetcher: Got non-200 status code: {resp.status} for {url}")
                    
                    # Return empty string for any failure case
                    return ""
        except Exception as e:
            from ..utils.logging_setup import setup_logger
            logger = setup_logger(name=__name__)
            logger.error(f"HttpFetcher: Error fetching {url}: {str(e)}")
            return ""
