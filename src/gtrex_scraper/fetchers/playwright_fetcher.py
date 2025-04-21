"""
Fetches HTML content by launching a headless or non-headless browser with Playwright.
Useful for sites that require JavaScript rendering or have CAPTCHAs.
"""

import asyncio
from urllib.parse import urlparse

import pyautogui
import pygetwindow as gw
from patchright.async_api import async_playwright

from ..utils.logging_setup import setup_logger
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

class PlaywrightFetcher(BaseFetcher):
    def __init__(self, headless=False):
        """
        Initialize the Playwright fetcher.
        
        Args:
            headless: Whether to run the browser in headless mode (invisible)
        """
        self.headless = headless
        self.wait_selectors = {
            "tandfonline.com": "div.page-body.pagefulltext",
            "researchgate.net": "section.lite-page__content",
            "academic.oup.com": "#ContentColumn > div.content-inner-wrap > div.article-body.js-content-body",
            "journals.sagepub.com": "div#abstracts",
            "sciencedirect.com": "div#abstracts",
            "heinonline.org": "#results > center > span.cite_title",
        }
    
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

    async def fetch(self, url: str):
        """
        Launch a browser with Playwright, navigate to the URL, and handle any CAPTCHAs.
        
        Args:
            url: The URL to fetch
            
        Returns:
            str: The page content after rendering
        """
        try:
            # Check if we should use headers for this domain
            use_headers = self.should_use_headers(url)
            
            async with async_playwright() as p:
                # Launch browser with appropriate settings
                browser = await p.chromium.launch(
                    headless=self.headless, 
                    args=["--window-size=1200,800", "--window-position=-800,-1200"]
                )
                
                # Create context with or without headers
                if use_headers:
                    context = await browser.new_context()
                else:
                    # Create a minimal context without standard headers
                    context = await browser.new_context(
                        user_agent="",  # Empty user agent
                        viewport={"width": 1200, "height": 800}
                    )
                
                page = await context.new_page()
                await page.goto(url, wait_until="load")
                
                # Handle CAPTCHA if present
                await self._handle_captcha_if_needed(page, url)
                
                # Wait for domain-specific content to load
                domain = urlparse(url).netloc.replace("www.", "")
                selector = self.wait_selectors.get(domain, "body")
                
                try:
                    await page.wait_for_function(
                        """(selector) => {
                            const el = document.querySelector(selector);
                            return el && el.textContent.trim().length > 0;
                        }""",
                        arg=selector,
                        timeout=15000
                    )
                except Exception:
                    logger.warning(f"Timed out waiting for content selector '{selector}' for {url}")
                
                # Extract content
                content = await page.content()
                
                # Close browser
                await browser.close()
                return content
        except Exception as e:
            logger.error(f"Error fetching {url} with Playwright: {e}")
            return ""

    async def _handle_captcha_if_needed(self, page, url):
        """
        Handle CAPTCHA challenges that may appear on the page.
        Includes specific handling for Cloudflare Turnstile and domain-specific CAPTCHAs.
        
        Args:
            page: Playwright page object
            url: The URL being fetched
        """
        # Check if we should use headers for this domain
        use_headers = self.should_use_headers(url)
        
        domain = urlparse(url).netloc.replace("www.", "")
        await asyncio.sleep(3)
        
        # Check if there's a CAPTCHA (Cloudflare's "Just a moment..." page)
        async def is_turnstile():
            return await page.title() == 'Just a moment...'
        
        if not await is_turnstile():
            logger.info("✅ No CAPTCHA detected")
            return
        
        # Handle ScienceDirect CAPTCHA differently
        if domain == "sciencedirect.com":
            logger.warning(f"⚠️ CAPTCHA detected on {domain}")
            async with page.expect_navigation(wait_until='domcontentloaded'):
                await self._click_checkbox_with_mouse(page)
        else:
            # For other domains with CAPTCHAs
            logger.warning(f"⚠️ CAPTCHA detected on {domain}")
            await page.reload(wait_until='load')
            await asyncio.sleep(1)
            
            if not await is_turnstile():
                logger.info(f"✅ CAPTCHA gone after reload on {domain}")
                return
                
            logger.warning(f"⚠️ Still CAPTCHA on {domain} after reload. Trying to solve...")
            
            # Try to find and click the Turnstile checkbox
            try:
                turnstile_frame = await self._find_turnstile_frame(page)
                if turnstile_frame:
                    await turnstile_frame.click("input[type='checkbox']")
                    
                    if await is_turnstile():
                        logger.warning(f"⚠️ Still CAPTCHA on {domain} after attempts.")
                    else:
                        logger.info(f"✅ CAPTCHA solved on {domain}")
                else:
                    logger.warning("No Turnstile iframe found, trying to proceed anyway")
            except Exception as e:
                logger.error(f"Error during CAPTCHA solving on {domain}: {e}")
    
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
            
            if turnstile_frame:
                await turnstile_frame.wait_for_selector(
                    "input[type='checkbox']", 
                    state="visible", 
                    timeout=15000
                )
            
            return turnstile_frame
        except Exception as e:
            logger.error(f"Error finding Turnstile frame: {e}")
            return None
    
    async def _click_checkbox_with_mouse(self, page):
        """
        Use pyautogui to physically move the mouse and click the CAPTCHA checkbox.
        This is needed for some CAPTCHAs that detect programmatic clicks.
        
        Args:
            page: Playwright page object
        """
        try:
            turnstile = await self._find_turnstile_frame(page)
            if not turnstile:
                return
                
            checkbox = await turnstile.wait_for_selector(
                "input[type='checkbox']", 
                state="visible", 
                timeout=15000
            )
            
            # Get the position of the checkbox
            checkbox_box = await checkbox.bounding_box()
            
            # Get the window position
            left, top, width, height = gw.getWindowGeometry("Chromium")
            
            # Calculate screen coordinates
            x = checkbox_box["x"] + checkbox_box["width"] / 2
            y = checkbox_box["y"] + checkbox_box["height"] / 2
            screen_x = left + x
            screen_y = top + y + 90  # Adjust for window chrome
            
            # Remember original mouse position
            original_mouse_pos = pyautogui.position()
            
            # Move mouse and click
            pyautogui.moveTo(screen_x, screen_y, duration=0.5)
            pyautogui.click(clicks=9)  # Multiple clicks to ensure it registers
            
            # Return mouse to original position
            pyautogui.click(clicks=1, x=original_mouse_pos[0], y=original_mouse_pos[1], duration=0)
        except Exception as e:
            logger.error(f"Error clicking checkbox with mouse: {e}")
