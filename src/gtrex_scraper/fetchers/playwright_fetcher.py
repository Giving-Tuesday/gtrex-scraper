"""
PlaywrightFetcher

Fetches HTML content using a shared browser instance with multiple tabs.
Useful for sites that require JavaScript rendering or have CAPTCHAs.
"""

import asyncio
import atexit
import base64
from urllib.parse import urlparse

import pyautogui
import pygetwindow as gw
from patchright.async_api import async_playwright, expect

from gtrex_scraper.models import FetcherResponse

from ..utils import extract_domain, setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

# Shared browser state
_shared_browser = None
_shared_context = None
_browser_lock = asyncio.Lock()
_tab_creation_lock = asyncio.Lock()
_mouse_lock = asyncio.Lock()
_is_browser_initializing = False
_active_tabs = 0
_max_tabs = 10  # Maximum number of concurrent tabs
_active_pages = {}  # Dictionary to track active pages by domain
_solved_captcha_domains = set()  # Set of domains where CAPTCHAs have been solved
_captcha_solving_locks = {}

# Cleanup function to ensure browser is closed on exit
def _cleanup_browser():
    # This will be called when the Python process exits
    # We can't use asyncio here, so we'll just log a message
    logger.info("Python process exiting, browser cleanup may be needed")

# Register the cleanup function
atexit.register(_cleanup_browser)

class PlaywrightFetcher(BaseFetcher):
    WAIT_SELECTORS = {
        "tandfonline.com": "div.page-body.pagefulltext",
        "researchgate.net": "section.lite-page__content",
        "academic.oup.com": "#ContentColumn > div.content-inner-wrap > div.article-body.js-content-body",
        "journals.sagepub.com": "div#abstracts",
        "sciencedirect.com": "div#mathjax-container",
        "heinonline.org": "#results > center > span.cite_title",
        "jstor.org": "div#turnaway-mount-point"
    }
    DOMAINS_REQUIRING_MOUSE_MOVEMENT = ["researchgate.net", "sciencedirect.com"]
    
    def __init__(self, headless=False, minimal=False, use_proxy=None):
        """
        Initialize the shared browser fetcher.
        
        Args:
            headless: Whether to run the browser in headless mode (invisible)
            minimal: Whether to use minimal mode (only load document and script resources)
            use_proxy: Whether to use a proxy for requests
        """
        super().__init__(use_proxy=use_proxy)
        self.headless = headless
        self.minimal = minimal
    
    def can_fetch(self, article_info) -> bool:
        """
        Determine if this fetcher should be used for the given article.
        We use Playwright for sites that require JavaScript rendering or have CAPTCHAs.
        
        Args:
            article_info: Dictionary with article information, including domain
            
        Returns:
            bool: True if this fetcher should be used
        """
        domain = article_info.get("domain", "")
        # Sites known to require JS rendering or have CAPTCHAs
        domains_requiring_playwright = {
            "tandfonline.com",
            "researchgate.net",
            "sciencedirect.com",
            "journals.sagepub.com",
            "academic.oup.com"
        }
        return domain in domains_requiring_playwright

    async def fetch(self, article_metadata: dict) -> FetcherResponse:
        """
        Navigate to the URL in a new tab of the shared browser and handle any CAPTCHAs.
        
        Args:
            article_metadata: Dictionary containing article information including URL
            
        Returns:
            FetcherResponse: The standardized response object
        """
        # Extract URL from metadata
        url = article_metadata.get("url", "")
        if not url:
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=["No URL provided in metadata"]
            )
        
        global _shared_browser, _shared_context, _active_tabs, _active_pages
        
        try:
            # Check if we should use headers for this domain
            use_headers = self.should_use_headers(url)
            
            # Initialize or get the shared browser
            browser_context = await self._get_browser_context(use_headers)
            if not browser_context:
                logger.error("Failed to initialize browser context")
                return self.create_response(
                    content_type="error",
                    article_metadata=article_metadata,
                    errors=["Failed to initialize browser context"]
                )
            
            # Increment active tabs counter
            _active_tabs += 1
            
            # Create a new page (tab)
            async with _tab_creation_lock:
                page = await browser_context.new_page()
            
            try:
                # Extract domain from URL
                domain = urlparse(url).netloc.replace("www.", "")
                
                # Add page to active pages for this domain
                if domain not in _active_pages:
                    _active_pages[domain] = []
                _active_pages[domain].append(page)
                
                # Set up a flag to track if we've detected a PDF
                is_pdf = False
                pdf_url = None

                # Set up a response listener to detect PDFs
                def check_for_pdf(response):
                    nonlocal is_pdf, pdf_url
                    content_type = response.headers.get("content-type", "").lower()
                    if "pdf" in content_type:
                        is_pdf = True
                        pdf_url = response.url
                        logger.info(f"Detected PDF response: {response.url}")

                # Add the listener before navigation
                page.on("response", check_for_pdf)
                
                response = await page.goto(url, wait_until="load")
                
                # Handle CAPTCHA if present
                await self._handle_captcha_if_needed(page, url)

                if not is_pdf:
                    # Wait for domain-specific content to load
                    selector = self.WAIT_SELECTORS.get(domain, "body")
                    
                    try:
                        await page.wait_for_function(
                            """(selector) => {
                                const el = document.querySelector(selector);
                                return el && el.textContent.trim().length > 0;
                            }""",
                            arg=selector,
                            timeout=15000
                        )
                        text = await page.content()
                        content = None
                        content_type = response.headers.get("content-type","Unknown")
                    except Exception:
                        logger.warning(f"Timed out waiting for content selector '{selector}' for {url}")
                        text = await page.content()  # Get content anyway
                        content = None
                        content_type = response.headers.get("content-type","Unknown")

                if is_pdf:
                    if pdf_url and pdf_url != page.url:
                        await page.goto(pdf_url, wait_until="networkidle")
                    content = await self._download_pdf_content(page)
                    text = None
                    content_type = "application/pdf"

                # Get response headers and status if available
                headers = {}
                status = None
                if response:
                    headers = response.headers
                    status = response.status

                # Try to import FastPlaywrightFetcher to register this page
                try:
                    from .fast_playwright_fetcher import FastPlaywrightFetcher
                    domain = extract_domain(page.url)
                    if domain:
                        # Register this page for fast fetching of other URLs from this domain
                        await FastPlaywrightFetcher.register_domain_page(domain, page)
                except ImportError:
                    # This is fine, just means FastPlaywrightFetcher isn't available
                    pass
                
                fetcher_response = self.create_response(
                    content_type=content_type,
                    content=content,
                    text=text,
                    fetch_metadata={
                        "status_code": status,
                        "headers": headers,
                        "url": page.url
                    },
                    article_metadata=article_metadata
                )
                
                # Handle PDF download if needed
                return await self.handle_pdf_download(fetcher_response, url, article_metadata)
            finally:
                # Always close the page, remove from active pages, and decrement the counter
                await page.close()
                if domain in _active_pages and page in _active_pages[domain]:
                    _active_pages[domain].remove(page)
                    if not _active_pages[domain]:
                        del _active_pages[domain]
                _active_tabs -= 1
                
        except Exception as e:
            logger.error(f"Error fetching {url} with PlaywrightFetcher: {e}")
            return self.create_response(
                content_type="error",
                article_metadata=article_metadata,
                errors=[str(e)]
            )
        
    async def _get_browser_context(self, use_headers=True):
        """
        Get or initialize the shared browser context.
        
        Args:
            use_headers: Whether to use headers for this context
            
        Returns:
            BrowserContext: The browser context to use
        """
        global _shared_browser, _shared_context, _browser_lock, _is_browser_initializing
        
        async with _browser_lock:
            # If browser is already initializing, wait a bit and check again
            retry_count = 0
            while _is_browser_initializing and retry_count < 10:
                # Release the lock while waiting
                _browser_lock.release()
                await asyncio.sleep(1)
                retry_count += 1
                await _browser_lock.acquire()
            
            # If browser is still initializing after retries, give up
            if _is_browser_initializing:
                logger.error("Browser initialization is taking too long")
                return None
            
            # If browser doesn't exist, initialize it
            if _shared_browser is None:
                try:
                    _is_browser_initializing = True
                    
                    # Launch the browser
                    playwright = await async_playwright().start()
            
                    browser_args = ["--window-size=1200,800", "--window-position=-800,-1200", '--disable-features=site-per-process']
                    browser_options = {"headless": self.headless, "args": browser_args}
                
                    if self.use_proxy and self.proxy:
                        browser_options["proxy"] = self.proxy["browser"]
                        logger.info("Configured Playwright to use proxy")
                        
                    _shared_browser = await playwright.chromium.launch(**browser_options)
                    
                    # Create the context
                    if use_headers:
                        _shared_context = await _shared_browser.new_context()
                    else:
                        # Create a minimal context without standard headers
                        _shared_context = await _shared_browser.new_context(
                            user_agent="",  # Empty user agent
                            viewport={"width": 1200, "height": 800}
                        )
                    if self.minimal:
                        await _shared_context.route(
                            "**/*",
                            lambda route, request: (
                                route.continue_() if request.resource_type in ("document", "script") else route.abort()
                            ),
                        )
                    logger.info("Shared browser initialized successfully")
                except Exception as e:
                    logger.error(f"Error initializing shared browser: {e}")
                    _shared_browser = None
                    _shared_context = None
                    return None
                finally:
                    _is_browser_initializing = False
            
            return _shared_context

    async def _handle_captcha_if_needed(self, page, url):
        """
        Handle CAPTCHA challenges that may appear on the page.
        Uses domain-specific locks to prevent multiple concurrent CAPTCHA solving attempts.
        
        Args:
            page: Playwright page object
            url: The URL being fetched
        """
        global _solved_captcha_domains, _active_pages, _captcha_solving_locks
        
        domain = urlparse(url).netloc.replace("www.", "")
        
        # Create a domain-specific lock if it doesn't exist
        if domain not in _captcha_solving_locks:
            _captcha_solving_locks[domain] = asyncio.Lock()
        
        # Define the function to check for CAPTCHA
        async def is_turnstile():
            return await page.title() == 'Just a moment...'
        
        # If this domain has already had a CAPTCHA solved, try reloading first
        if domain in _solved_captcha_domains:
            logger.info(f"Domain {domain} has previously solved CAPTCHAs, reloading page first")
            await page.reload(wait_until="load")
            
            # Check if CAPTCHA is gone after reload
            if not await is_turnstile():
                logger.info("✅ No CAPTCHA after reload for previously solved domain")
                return
            
            # If we're here, CAPTCHA persists after reload
            logger.warning(f"⚠️ CAPTCHA still present after reload for domain {domain}")
        
        # Check if there's a CAPTCHA
        if not await is_turnstile():
            logger.info("✅ No CAPTCHA detected")
            return
        
        # If we get here, we need to solve the CAPTCHA
        # But first, acquire the domain-specific lock to ensure only one tab tries to solve it
        async with _captcha_solving_locks[domain]:
            # Check again if the domain has been solved while we were waiting for the lock
            if domain in _solved_captcha_domains:
                logger.info(f"Domain {domain} was solved by another tab while waiting, reloading")
                await page.reload(wait_until="load")
                
                # Check if CAPTCHA is gone after reload
                if not await is_turnstile():
                    logger.info("✅ No CAPTCHA after reload for newly solved domain")
                    return
                
                # If still present, continue with solving
                logger.warning(f"⚠️ CAPTCHA still present after reload for newly solved domain {domain}")
            
            # Now we're the only one trying to solve this domain's CAPTCHA
            logger.warning(f"⚠️ CAPTCHA detected on {domain}, attempting to solve")
            async with page.expect_navigation(wait_until='domcontentloaded'):
                # await asyncio.sleep(2)
                captcha_solved = await self._click_checkbox_with_mouse(page)
                await page.wait_for_selector('iframe[src*="turnstile"], iframe[src*="cloudflare"]', timeout=10000, state='detached')
                # If CAPTCHA was solved, add domain to solved list and reload other tabs
                if captcha_solved:
                    await self._handle_solved_captcha(domain, page)
    
    async def _handle_solved_captcha(self, domain, current_page):
        """
        Handle actions after a CAPTCHA has been solved for a domain.
        Reloads other pages from the same domain concurrently to see if they can now access content.
        
        Args:
            domain: The domain that had a CAPTCHA solved
            current_page: The page that had its CAPTCHA solved
        """
        global _solved_captcha_domains, _active_pages
        
        # Add domain to the set of domains with solved CAPTCHAs
        _solved_captcha_domains.add(domain)
        logger.info(f"Added {domain} to solved CAPTCHA domains")
        
        # Get all other active pages for this domain
        if domain in _active_pages:
            other_pages = [p for p in _active_pages[domain] if p != current_page]
            
            if other_pages:
                logger.info(f"Reloading {len(other_pages)} other pages for domain {domain} concurrently")
                
                # Define a helper function to reload a single page
                async def reload_page(page):
                    try:
                        logger.info(f"Starting reload for page with URL: {page.url}")
                        await page.reload(wait_until="load")
                        
                        # Check if page still has CAPTCHA
                        has_captcha = await page.title() == 'Just a moment...'
                        
                        if not has_captcha:
                            logger.info("✅ Page reloaded successfully after CAPTCHA was solved on another tab")
                        else:
                            logger.warning("⚠️ Page still has CAPTCHA after reload")
                    except Exception as e:
                        logger.error(f"Error reloading page after CAPTCHA solved: {e}")
                
                # Create reload tasks for all pages
                reload_tasks = [reload_page(page) for page in other_pages]
                
                # Execute all reload tasks concurrently
                await asyncio.gather(*reload_tasks)
                logger.info(f"All {len(other_pages)} pages have been reloaded concurrently")
    
    async def _find_turnstile_frame(self, page):
        """
        Find the iframe containing the Turnstile CAPTCHA.
        
        Args:
            page: Playwright page object
            
        Returns:
            Frame: The Turnstile iframe if found, None otherwise
        """
        turnstile_frame = None
        try:
            # Look through all frames for Turnstile
            for frame in page.frames:
                if frame.url and ("turnstile" in frame.url or "cloudflare" in frame.url):
                    turnstile_frame = frame
                    logger.info(f"Found Turnstile iframe: {frame.url}")
                    break
            return turnstile_frame
        except Exception as e:
            logger.error(f"Error finding Turnstile frame: {e}")
            return None
    
    async def _click_checkbox_with_mouse(self, page):
        """
        Use pyautogui to physically move the mouse and click the CAPTCHA checkbox.
        
        Args:
            page: Playwright page object
            
        Returns:
            bool: True if CAPTCHA was successfully clicked, False otherwise
        """
        try:
            turnstile = await self._find_turnstile_frame(page)
            if not turnstile:
                return False
            

            checkbox = turnstile.locator("input[type='checkbox']")
            await expect(checkbox).to_be_editable(timeout=10000)

            # Get the position of the checkbox
            checkbox_box = await checkbox.bounding_box()
            
            # Get the window position
            left, top, width, height = gw.getWindowGeometry("Chromium")
            
            # Calculate screen coordinates
            x = checkbox_box["x"] + checkbox_box["width"] / 2
            y = checkbox_box["y"] + checkbox_box["height"] / 2
            screen_x = left + x
            screen_y = top + y + 90  # Adjust for window chrome
            
            # Acquire the mouse lock before performing mouse operations
            async with _mouse_lock, _tab_creation_lock:
                logger.info(f"Acquired mouse and tab creation locks for CAPTCHA at ({screen_x}, {screen_y})")

                # Bring tab to front ONLY inside both locks
                await page.bring_to_front()
                await asyncio.sleep(0.5)
                
                # Remember original mouse position
                original_mouse_pos = pyautogui.position()
                
                # Move mouse and click
                pyautogui.moveTo(screen_x, screen_y, duration=0.5)
                pyautogui.click(clicks=9)  # Multiple clicks to ensure it registers
                
                # Return mouse to original position
                pyautogui.moveTo(original_mouse_pos[0], original_mouse_pos[1], duration=0)
                pyautogui.click(clicks=2)
                
                # Add a small delay to ensure CAPTCHA registers
                await asyncio.sleep(1)
                
                logger.info("Released mouse and tab creation locks after CAPTCHA click")
                
                return True
                
        except Exception as e:
            logger.error(f"Error clicking checkbox with mouse: {e}")
            return False

    @staticmethod
    async def close_shared_browser():
        """
        Explicitly close the shared browser instance.
        This should be called when the application is shutting down.
        """
        global _shared_browser, _shared_context, _browser_lock, _active_pages, _solved_captcha_domains
        
        async with _browser_lock:
            if _shared_browser:
                try:
                    await _shared_browser.close()
                    logger.info("Shared browser closed successfully")
                except Exception as e:
                    logger.error(f"Error closing shared browser: {e}")
                finally:
                    _shared_browser = None
                    _shared_context = None
                    _active_pages = {}
                    _solved_captcha_domains = set()

    @staticmethod
    async def _download_pdf_content(page):
        try:
            # Get the URL from the page
            url = page.url
            
            b64 = await page.evaluate("""
            async url => {
            const res = await fetch(url, { credentials: 'include' });
            const blob = await res.blob();
            return await new Promise(resolve => {
                const reader = new FileReader();
                reader.onloadend = () => resolve(reader.result.split(',')[1]);
                reader.readAsDataURL(blob);
            });
            }
            """, url)
            pdf_bytes = base64.b64decode(b64)
            return pdf_bytes
        except Exception as e:
            logger.error(f"Error downloading PDF with Playwright: {e}")
            return None
