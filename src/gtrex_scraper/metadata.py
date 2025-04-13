import asyncio
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import curl_cffi.requests as curl_requests
import pandas as pd
import pyautogui
import pygetwindow as gw
import requests
from bs4 import BeautifulSoup
from patchright.async_api import async_playwright
from .scraper import GoogleScholarScraper
from .utils import DOCUMENTS_DIR, PROJECT_DIR
from .logging_setup import setup_logger

# Set up logger using the centralized logging setup
logger = setup_logger(name='MetadataExtractor', log_file=PROJECT_DIR / "scraper.log")


class MetadataExtractor:

    @staticmethod
    async def find_turnstile_frame(page):
        turnstile_frame = None
        while True:
            for frame in page.frames:
                if frame.url and ("turnstile" in frame.url or "cloudflare" in frame.url):
                    turnstile_frame = frame
                    logger.info(f"Found Turnstile iframe: {frame.url}")
                    break
            else:
                await page.wait_for_timeout(100)
                continue
            break

        await turnstile_frame.wait_for_selector("input[type='checkbox']", state="visible", timeout=15000)
        return turnstile_frame
    
    @staticmethod
    async def click_checkbox_with_mouse(page):
        turnstile = await MetadataExtractor.find_turnstile_frame(page)
        checkbox = await turnstile.wait_for_selector("input[type='checkbox']", state="visible", timeout=15000)
        checkbox_box = await checkbox.bounding_box()

        left, top, width, height = gw.getWindowGeometry("Chromium")
        x = checkbox_box["x"] + checkbox_box["width"] / 2
        y = checkbox_box["y"] + checkbox_box["height"] / 2
        screen_x = left + x
        screen_y = top + y + 90
        original_mouse_pos = pyautogui.position()
        pyautogui.moveTo(screen_x, screen_y, duration=0.5)
        pyautogui.click(clicks=9)
        pyautogui.click(clicks=1,x=original_mouse_pos[0], y=original_mouse_pos[1], duration=0)

    @staticmethod
    async def click_verify(page):
        domain = urlparse(page.url).netloc.replace("www.", "")
        await asyncio.sleep(3)
        async def is_turnstile():
            return await page.title() == 'Just a moment...'

        if not await is_turnstile():
            logger.info("✅ No CAPTCHA")
            return
        
        if domain == "sciencedirect.com":
            logger.warning(f"⚠️ CAPTCHA detected on {domain}")
            async with page.expect_navigation(wait_until='domcontentloaded'):
                await MetadataExtractor.click_checkbox_with_mouse(page)

        else:
            # log domain that captcha was detected on
            logger.warning(f"⚠️ CAPTCHA detected on {domain}")
            await page.reload(wait_until='load')
            await asyncio.sleep(1)

            if not await is_turnstile():
                logger.info(f"✅ CAPTCHA gone after reload on {domain}")
                return
            # log stil captcha on domain
            logger.warning(f"⚠️ Still CAPTCHA on {domain} after reload. Trying to solve...")

            # Try to find the Turnstile iframe
            try:
                turnstile_frame = await MetadataExtractor.find_turnstile_frame(page)
                await turnstile_frame.click("input[type='checkbox']")
            
                if not turnstile_frame:
                    logger.warning("No Turnstile iframe found, trying to proceed anyway")
                    return

                if await is_turnstile():
                    # log the domain that still has captcha
                    logger.warning(f"⚠️ Still CAPTCHA on {domain} after attempts.")
                else:
                    logger.info(f"✅ CAPTCHA solved on {domain}")
                    
            except Exception as e:
                logger.error(f"Error during CAPTCHA solving on {domain}: {e}")


    @staticmethod
    async def _fetch_with_playwright(url, domain, pdf=False):
        p = await async_playwright().start()
        browser = await p.chromium.launch(headless=False, args=["--window-size=1200,800", "--window-position=-800,-1200"])
        page = await browser.new_page()
        await page.goto(url, wait_until="load")
        await MetadataExtractor.click_verify(page)
        
        if pdf:
            # For PDFs, return the page, browser, and playwright instance so the caller can handle them
            return {"page": page, "browser": browser, "playwright": p}

        selector = MetadataExtractor.WAIT_SELECTORS[domain]
        await page.wait_for_function(
            """(selector) => {
                const el = document.querySelector(selector);
                return el && el.textContent.trim().length > 0;
            }""",
            arg=selector
        )
        content = await page.content()
        await browser.close()
        await p.stop()
        return content

    @staticmethod
    async def _get_pdf_content_with_playwright(url, domain):
        try:
            result = await MetadataExtractor._fetch_with_playwright(url, domain, pdf=True)
            page = result["page"]
            browser = result["browser"]
            p = result["playwright"]
            
            # Wait for the PDF to load
            await asyncio.sleep(3)
            
            # Get the PDF content
            pdf_content = await page.pdf()
            
            # Clean up
            await browser.close()
            await p.stop()
            
            return pdf_content
        except Exception as e:
            logger.error(f"Error getting PDF content with Playwright: {e}")
            return None

    @staticmethod
    def _use_playwright(url, key, domain, pdf=False):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            if pdf:
                pdf_content = loop.run_until_complete(MetadataExtractor._get_pdf_content_with_playwright(url, domain))
                return {"key": key, "domain": domain, "pdf_content": pdf_content, "fail": pdf_content is None}
            else:
                content = loop.run_until_complete(MetadataExtractor._fetch_with_playwright(url, domain, pdf=False))
                return {"key": key, "domain": domain, "soup": BeautifulSoup(content, 'lxml'), "fail": False}
        except Exception as e:
            logger.error(f"Error fetching {url} with Playwright: {e}")
            return {"key": key, "domain": domain, "soup": BeautifulSoup(), "fail": True}

    def get_soup(self, record):
        if record["domain"] in ["tandfonline.com", "researchgate.net", "sciencedirect.com", "journals.sagepub.com"]:
            result = MetadataExtractor._use_playwright(record["url"], record["key"], record["domain"])
            
            # Check if we got a valid response with content
            if not result["fail"] and result["soup"]:
                # Try to extract keywords and abstract
                domain = record["domain"]
                soup = result["soup"]
                keywords = self.KEYWORD_EXTRACTORS[domain](soup)
                abstract = self.ABSTRACT_EXTRACTORS[domain](soup)
                
                # If both are None, try download_pdf
                if keywords is None and abstract is None:
                    logger.info(f"No keywords or abstract found for {record['url']}, trying download_pdf")
                    pdf_result = self.download_pdf(record)
                    return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": False, "is_pdf": True}
            
            return result
        
        headers = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',}
        response = requests.get(record["url"], headers=headers)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'lxml')
            
            # Check if domain has extractors and try them
            domain = record["domain"]
            if domain in self.KEYWORD_EXTRACTORS or domain in self.ABSTRACT_EXTRACTORS:
                keywords = self.KEYWORD_EXTRACTORS[domain](soup)
                abstract = self.ABSTRACT_EXTRACTORS[domain](soup)
                
                # If both are None, try download_pdf
                if keywords is None and abstract is None:
                    logger.info(f"No keywords or abstract found for {record['url']}, trying download_pdf")
                    pdf_result = self.download_pdf(record)
                    return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": False, "is_pdf": True}
            
            return {"key": record["key"], "domain": record["domain"], "soup": soup, "fail": False}
        
        # Handle non-200 responses
        if response.status_code != 200:
            logger.info(f"Got {response.status_code} from requests for {record['url']}, trying curl_requests")
            response = curl_requests.get(record["url"], impersonate='safari', headers=headers)
            # If curl_requests returns a 403, use patchright
            if response.status_code == 403:
                logger.info(f"Got 403 from curl_requests for {record['url']}, trying with Playwright")
                result = MetadataExtractor._use_playwright(record["url"], record["key"], record["domain"])
                
                # Check if we got a valid response with content
                if not result["fail"] and result["soup"]:
                    # Try to extract keywords and abstract
                    domain = record["domain"]
                    soup = result["soup"]
                    keywords = self.KEYWORD_EXTRACTORS[domain](soup)
                    abstract = self.ABSTRACT_EXTRACTORS[domain](soup)
                    
                    # If both are None, try download_pdf
                    if keywords is None and abstract is None:
                        logger.info(f"No keywords or abstract found for {record['url']}, trying download_pdf")
                        pdf_result = self.download_pdf(record)
                        return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": False, "is_pdf": True}
                
                return result
            elif response.status_code != 200:
                return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": True}
            
            # For successful curl_requests, check extractors again
            soup = BeautifulSoup(response.text, 'lxml')
            domain = record["domain"]
            if domain in self.KEYWORD_EXTRACTORS or domain in self.ABSTRACT_EXTRACTORS:
                keywords = self.KEYWORD_EXTRACTORS[domain](soup)
                abstract = self.ABSTRACT_EXTRACTORS[domain](soup)
                
                # If both are None, try download_pdf
                if keywords is None and abstract is None:
                    logger.info(f"No keywords or abstract found for {record['url']}, trying download_pdf")
                    pdf_result = self.download_pdf(record)
                    return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": False, "is_pdf": True}
        
        return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(response.text, 'lxml'), "fail": False}
    
    @staticmethod
    def find_largest_dict(s):
        stack = []
        largest_dict = None
        largest_start, largest_end = -1, -1

        for i, char in enumerate(s):
            if char == "{":
                stack.append(i)  # Push the index of '{'
            elif char == "}":
                if stack:
                    start = stack.pop()  # Pop the last '{' index
                    if not stack:  # If stack is empty, this is an outermost dict
                        if (largest_end - largest_start) < (i - start):
                            largest_start, largest_end = start, i

        if largest_start != -1:
            largest_dict = s[largest_start:largest_end + 1]

        return largest_dict
    
    @staticmethod
    def parse_ld_json_to_zotero(soup):
        try:
            script = soup.find("script", type='application/ld+json')
            if not script or not script.string:
                return {"abstractNote": None, "tags": []}
                
            data = json.loads(script.string)
            if 'mainEntity' in data:
                data = data['mainEntity']
            
            doi_url = data.get("url") or data.get("sameAs", "")
            doi = None
            if doi_url:
                if "doi.org/" in doi_url:
                    doi = doi_url.split("doi.org/")[-1]
                elif "dx.doi.org/" in doi_url:
                    doi = doi_url.split("dx.doi.org/")[-1]

            def parse_creators(authors):
                creators = []
                for author in authors:
                    if isinstance(author, dict) and "name" in author:
                        name_parts = author["name"].split(",", 1)
                        last = name_parts[0].strip()
                        first = name_parts[1].strip() if len(name_parts) > 1 else ""
                        creators.append({
                            "firstName": first,
                            "lastName": last,
                            "creatorType": "author"
                        })
                return creators
            
            return {
                "title": data.get("name") or data.get("headline"),
                "abstractNote": data.get("description"),
                "creators": parse_creators(data.get("author", [])),
                "date": pd.to_datetime(data.get("datePublished"), errors="coerce"),
                "publicationTitle": data.get("isPartOf", {}).get("isPartOf", {}).get("name"),
                "volume": data.get("isPartOf", {}).get("volumeNumber"),
                "issue": data.get("isPartOf", {}).get("issueNumber"),
                "start_page": data.get("pageStart"),
                "end_page": data.get("pageEnd"),
                "language": data.get("inLanguage", "en"),
                "tags": [{"tag": kw, "type": 1} for kw in data.get("keywords", [])],
                "doi": doi,
                "url": data.get("url"),
                "itemType": "journalArticle",  # Based on @type: "ScholarlyArticle"
                "ISSN": data.get("isPartOf", {}).get("isPartOf", {}).get("issn", [None])[0],
                "publisher": data.get("publisher")
            }
        except Exception as e:
            logger.error(f"Error parsing JSON-LD data: {e}")
            return {"abstractNote": None, "tags": []}

    def parse_science_direct(self, soup):
        """
        Parse ScienceDirect HTML responses to extract comprehensive metadata.
        
        Args:
            soup: BeautifulSoup object containing the ScienceDirect page HTML
            
        Returns:
            Dictionary containing extracted metadata
        """
        script = soup.find("div", id='MathJax_Message').parent.find("script")
        if not script or not script.string:
            return {"abstractNote": None, "tags": []}
            
        data = json.loads(self.find_largest_dict(script.string))
        
        article = data.get("article", {})
        authors_data = data.get("authors", {}).get("content", [])
        abstract_parts = data.get("abstracts", {}).get("content", [])
        combined_items = data.get("combinedContentItems", [])
        
        def extract_authors(authors_data):
            creators = []
            for group in authors_data:
                for el in group.get("$$", []):
                    if el.get("#name") == "author":
                        first = last = ""
                        for detail in el.get("$$", []):
                            if detail.get("#name") == "given-name":
                                first = detail.get("_", "")
                            elif detail.get("#name") == "surname":
                                last = detail.get("_", "")
                        creators.append({
                            "firstName": first,
                            "lastName": last,
                            "creatorType": "author"
                        })
            return creators

        def extract_abstract(abstract_parts):
            if not abstract_parts:
                return None

            def extract_text_recursive(node):
                if isinstance(node, dict):
                    if "_name" in node and node["_name"] == "__text__" and "_" in node:
                        return node["_"]
                    if "_" in node:
                        return node["_"]
                    if "$$" in node:
                        return " ".join(extract_text_recursive(child) for child in node["$$"])
                elif isinstance(node, list):
                    return " ".join(extract_text_recursive(child) for child in node)
                return ""

            # Only keep the 'author' class (skip 'author-highlights')
            for section in abstract_parts:
                if section.get("$", {}).get("class") == "author":
                    return " ".join(
                        extract_text_recursive(block)
                        for block in section.get("$$", [])
                        if isinstance(block, dict)
                    ).strip()

            return None

        def extract_keywords(combined_items):
            tags = []

            for section in combined_items.get("content", []):
                if section.get("#name") == "keywords":
                    nested_keywords = section.get("$$", [])
                    for kw_block in nested_keywords:
                        if kw_block.get("#name") == "keywords":
                            for kw_item in kw_block.get("$$", []):
                                if kw_item.get("#name") == "keyword":
                                    for part in kw_item.get("$$", []):
                                        if part.get("#name") == "text" and "_" in part:
                                            tags.append({"tag": part["_"], "type": 1})
            return tags

        def extract_issn(article):
            return article.get("issn-primary-formatted")

        def to_datetime_safe(s):
            return pd.to_datetime(s, errors="coerce") if s else None

        # Mappings
        document_type_to_itemType = {
            "Research article": "journalArticle",
            "Review article": "journalArticle",
            "Short communication": "journalArticle",
            "Chapter": "bookSection",
            "Case report": "journalArticle",
            "Editorial": "journalArticle",
            "Letter to the editor": "journalArticle",
            "Conference abstract": "conferencePaper",
            "Data article": "dataset"
        }

        title = next((i.get("_") for i in article.get("title", {}).get("content", []) if i.get("#name") == "title"), None)
        abstract = extract_abstract(abstract_parts)
        creators = extract_authors(authors_data)
        tags = extract_keywords(combined_items)
        issn_electronic = extract_issn(article)

        dates = article.get("dates", {})
        issued_date = to_datetime_safe(dates.get("Publication date"))
        date_published_online = to_datetime_safe(dates.get("Available online"))
        raw_type = article.get("documentTypeLabel", "").strip()
        itemType = document_type_to_itemType.get(raw_type, "journalArticle")
        publisher = (
            article.get("publication-content", {}).get("imprintPublisher", {}).get("displayName")
            or article.get("publication-content", {}).get("publisherName")
        )

        return {
            "title": title,
            "abstractNote": abstract,
            "creators": creators,
            "tags": tags,
            "doi": article.get("doi"),
            "url": f'https://doi.org/{article.get("doi")}' if article.get("doi") else None,
            "publicationTitle": article.get("srctitle"),
            "volume": article.get("vol-first"),
            "issue": article.get("iss-first"),
            "start_page": article.get("first-fp"),
            "end_page": article.get("last-lp"),
            "language": article.get("language", "en"),
            "itemType": itemType,

            "publisher": article.get("publication-content", {}).get("imprintPublisher", {}).get("displayName"),
            "date": issued_date,
            "date_published_online": date_published_online,
            "ISSN_electronic": issn_electronic
        }

    # Dictionary mapping domains to their specific HTML elements for abstract extraction
    ABSTRACT_EXTRACTORS = defaultdict(lambda: lambda soup: None, {
        "taylorfrancis.com": lambda soup: soup.find("div", class_="book-content").get_text(strip=True) if soup.find("div", class_="book-content") else None,
        "tandfonline.com": lambda soup: soup.find(id='abstract').parent.find('p').get_text(strip=True) if soup.find(id='abstract') else None,
        "guilfordjournals.com": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "link.springer.com": lambda soup: (soup.find(id='Abs1').parent.get_text(strip=True) if soup.find(id='Abs1') else soup.find("section", {'data-title': 'About this book'}).get_text(strip=True) if soup.find("section", {'data-title': 'About this book'})else None ),
        "journals.uchicago.edu": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "dx.plos.org": lambda soup: soup.find("div",class_='abstract-content').get_text(strip=True) if soup.find("div",class_='abstract-content') else None,
        "onlinelibrary.wiley.com": lambda soup: soup.find("section",class_='article-section__abstract').find("div").get_text(strip=True) if soup.find("section",class_='article-section__abstract') else None,
        "journal.frontiersin.org": lambda soup: soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract').find("p").get_text(strip=True) if soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract') else None,
        "frontiersin.org": lambda soup: soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract').find("p").get_text(strip=True) if soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract') else None,
        "healthaffairs.org": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "emerald.com": lambda soup: soup.find("section",id='abstract').get_text(strip=True) if soup.find("section",id='abstract') else None,
        "degruyter.com": lambda soup: soup.find("h3",string='About this book').parent.get_text(strip=True) if soup.find("h3",string='About this book') else None,
        "journals.aom.org": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "sciencedirect.com": lambda soup: MetadataExtractor.parse_science_direct.__get__(MetadataExtractor, type)(soup).get("abstractNote"),
        "researchgate.net": lambda soup: soup.find("div",itemprop="description").get_text(strip=True) if soup.find("div",itemprop="description") else None,
        "academic.oup.com": lambda soup: soup.find("section",class_=re.compile('abstract')).get_text(strip=True) if soup.find("section",class_=re.compile('abstract')) else None,
        "mdpi.com": lambda soup: soup.find("meta",{'name':'dc.description'})['content'] if soup.find("meta",{'name':'dc.description'}) else None,
        "journals.sagepub.com": lambda soup: soup.find("section",id='abstract').get_text(strip=True) if soup.find("section",id='abstract') else None,
    })

    # Dictionary mapping domains to their specific HTML elements for keyword extraction
    KEYWORD_EXTRACTORS = defaultdict(lambda: lambda soup: None, {
        "taylorfrancis.com": lambda soup: json.loads(soup.find("script",type='application/ld+json').decode_contents())['genre'].split(",") if soup.find("script",type='application/ld+json') else None,
        "tandfonline.com": lambda soup: [keyword.string for keyword in soup.find("div",class_='hlFld-KeywordText').find_all("li")] if soup.find("div",class_='hlFld-KeywordText') else None,
        "link.springer.com": lambda soup: json.loads(soup.find("script",string=re.compile("window.dataLayer")).get_text(strip=True)[19:-1])[0]['Keywords'].split(", ") if soup.find("script",string=re.compile("window.dataLayer")) else None,
        "journals.uchicago.edu": lambda soup: soup.find('meta',{'name':'dc.Subject'})['content'].split("; ") if soup.find('meta',{'name':'dc.Subject'}) else None,
        "dx.plos.org": lambda soup: soup.find('meta',{'name':'keywords'})['content'].split(",") if soup.find('meta',{'name':'keywords'}) else None,
        "onlinelibrary.wiley.com": lambda soup: [keyword['content'] for keyword in soup.find_all("meta",{'name':'citation_keywords'})] if soup.find_all("meta",{'name':'citation_keywords'}) else None,
        "journal.frontiersin.org": lambda soup: soup.find('meta',{'name':'keywords'})['content'].split(",") if soup.find('meta',{'name':'keywords'}) else None,
        "frontiersin.org": lambda soup: soup.find('meta',{'name':'keywords'})['content'].split(",") if soup.find('meta',{'name':'keywords'}) else None,
        "healthaffairs.org": lambda soup: json.loads(MetadataExtractor.find_largest_dict(soup.find("script",string=re.compile("window.dataLayer")).get_text(strip=True)))['pageTopics'].split("|") if soup.find("script",string=re.compile("window.dataLayer")) else None,
        "emerald.com": lambda soup: soup.find('meta',{'name':'dc.Subject'})['content'].split(",") if soup.find('meta',{'name':'dc.Subject'}) else None,
        "degruyter.com": lambda soup: soup.find("meta",{'name':'citation_keywords'})['content'].split("; ") if soup.find("meta",{'name':'citation_keywords'}) else None,
        "journals.aom.org": lambda soup: soup.find('meta',{'name':'dc.Subject'})['content'].split("; ") if soup.find('meta',{'name':'dc.Subject'}) else None,
        "sciencedirect.com": lambda soup: [tag["tag"] for tag in MetadataExtractor.parse_science_direct.__get__(MetadataExtractor, type)(soup).get("tags", [])],
        "bristoluniversitypressdigital.com": lambda soup: [*set(keyword.string for keyword in soup.find_all("keyword"))] if soup.find_all("keyword") else None,
        "academic.oup.com": lambda soup: [keyword.string for keyword in soup.find("div", class_='kwd-group').find_all("a")] if soup.find("div", class_='kwd-group') else None,
        # "academic.oup.com": lambda soup: (lambda meta: [a.string for a in meta.find_all("a")] if meta else None)(soup.find("div", class_="article-metadata")),
        "mdpi.com": lambda soup: [keyword['content'] for keyword in soup.find_all('meta',{'name':'dc.subject'})] if soup.find_all('meta',{'name':'dc.subject'}) else None,
        "journals.sagepub.com": lambda soup: soup.find('meta',{'name':'dc.Subject'})['content'].split("; ") if soup.find('meta',{'name':'dc.Subject'}) else None
        

    })

    # Dictionary mapping domains to their specific CSS selectors for page loading
    WAIT_SELECTORS = defaultdict(lambda: "body", {
        "tandfonline.com": "div.page-body.pagefulltext",
        "researchgate.net": "section.lite-page__content",
        "academic.oup.com": "#ContentColumn > div.content-inner-wrap > div.article-body.js-content-body",
        "journals.sagepub.com": "div#abstracts",
        "sciencedirect.com": "div#abstracts",
    })

    # Dictionary mapping domains to their specific PDF URL extraction logic
    DOMAIN_PARSERS = {
        "search.proquest.com": {
            "col": "url",
            "function": lambda response: BeautifulSoup(response.text, 'lxml').find("div", class_='pdfEmbed').find("embed")['src']
        },
        "sciencedirect.com": {
            "col": "pdf_url",
            "function": lambda response: BeautifulSoup(response.text, 'lxml').find(string=re.compile("click", re.IGNORECASE)).parent.find("a")['href']
        }
    }

    def __init__(self, scraper: GoogleScholarScraper = None):
        self.scraper = scraper
        self.documents_dir = scraper.documents_dir if scraper else None
        self.original_df = None
        self.completed_df = None

    def download_pdf(self, row):
        domain = row['domain']
        headers = {
            'referer': 'https://scholar.google.com/',
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }
        
        pdf_content = None
        used_playwright = False

        if domain in self.DOMAIN_PARSERS:
            parser = self.DOMAIN_PARSERS[domain]
            response = curl_requests.get(row[parser['col']], headers=headers)

            if response.headers.get('Content-Type', '').lower().startswith('application/pdf'):
                pdf_content = response.content
            else:
                try:
                    pdf_url = parser['function'](response)
                    pdf_response = curl_requests.get(pdf_url, headers=headers)
                    if pdf_response.ok:
                        pdf_content = pdf_response.content
                    else:
                        # If curl_requests fails, use Playwright
                        logger.info(f"curl_requests failed for {pdf_url}, trying with Playwright")
                        playwright_result = self._use_playwright(pdf_url, row['key'], domain, pdf=True)
                        if not playwright_result["fail"] and "pdf_content" in playwright_result:
                            pdf_content = playwright_result["pdf_content"]
                            used_playwright = True
                            logger.info(f"Successfully got PDF with Playwright for {pdf_url}")
                        else:
                            logger.error(f"Failed to get PDF with Playwright for {pdf_url}")
                except Exception as e:
                    logger.error(f"Error extracting PDF URL from {row[parser['col']]}: {e}")
                    # If everything fails, try Playwright as a last resort
                    logger.info(f"Trying Playwright as a last resort for {row['url']}")
                    playwright_result = self._use_playwright(row['url'], row['key'], domain, pdf=True)
                    if not playwright_result["fail"] and "pdf_content" in playwright_result:
                        pdf_content = playwright_result["pdf_content"]
                        used_playwright = True
                        logger.info(f"Successfully got PDF with Playwright as last resort for {row['url']}")
                    else:
                        logger.error(f"Failed to get PDF with Playwright as last resort for {row['url']}")
        else:
            # Use pdf_url if available, otherwise use url
            pdf_url = row.get('pdf_url') if row.get('pdf_url') else row['url']
            pdf_response = curl_requests.get(pdf_url, headers=headers)
            if pdf_response.ok and pdf_response.headers.get('Content-Type', '').lower().startswith('application/pdf'):
                pdf_content = pdf_response.content
            else:
                # If curl_requests fails or response is not a PDF, use Playwright
                logger.info(f"curl_requests failed or response is not a PDF for {pdf_url}, trying with Playwright")
                playwright_result = self._use_playwright(pdf_url, row['key'], domain, pdf=True)
                if not playwright_result["fail"] and "pdf_content" in playwright_result:
                    pdf_content = playwright_result["pdf_content"]
                    used_playwright = True
                    logger.info(f"Successfully got PDF with Playwright for {pdf_url}")
                else:
                    logger.error(f"Failed to get PDF with Playwright for {pdf_url}")

        if pdf_content:
            pdf_path = self.documents_dir / f"{row['id']}.pdf"
            with open(pdf_path, 'wb') as f:
                f.write(pdf_content)
            row['pdf_path'] = pdf_path
            if used_playwright:
                logger.info(f"Saved PDF from Playwright to {pdf_path}")
            return row
        else:
            logger.error(f"Failed to download PDF for {row['url']}")
            return row

    def extract_metadata(self,info):
        key = info["key"]
        domain = info["domain"]
        soup = info["soup"]
        keywords = self.KEYWORD_EXTRACTORS[domain](soup)
        abstract = self.ABSTRACT_EXTRACTORS[domain](soup)
        
        return {
            "key": key,
            "keywords": keywords,
            "abstract": abstract
        }
        

    def fetch_incomplete_rows(self, df):
        df = df.copy()
        self.original_df = df
        
        # First pass: Process records with missing keywords
        keyword_records = df[(df['domain'].isin(MetadataExtractor.KEYWORD_EXTRACTORS)) & (df['tags'].isna())].to_dict(orient='records')
        keyword_keys = set(record['key'] for record in keyword_records)  # Keep track of processed keys
        
        total_records = len(keyword_records)
        logger.info(f"Starting to process {total_records} records for keywords")
        print(f"Starting to process {total_records} records for keywords")
        
        # Process keyword records
        articles = self._process_records_with_threadpool(keyword_records, "keyword")
        
        # Extract metadata and merge with original dataframe
        article_info = []
        for article in articles:
            article_info.append(self.extract_metadata(article))
        abstract_keyword_df = pd.DataFrame(article_info)

        df = df.merge(abstract_keyword_df, on=['key'], how='left')
        df['abstract'] = df['abstract'].combine_first(df.pop('abstractNote'))
        df['keywords'] = df['keywords'].combine_first(df.pop("tags"))
        
        # Second pass: Process records that still have missing abstracts AND weren't part of the first batch
        missing_abstract_records = df[
            (df['domain'].isin(MetadataExtractor.ABSTRACT_EXTRACTORS)) & 
            (df['abstract'].isna()) & 
            (~df['key'].isin(keyword_keys))  # Exclude records already processed
        ].to_dict(orient='records')
        
        if missing_abstract_records:
            total_records = len(missing_abstract_records)
            logger.info(f"Starting to process {total_records} additional records for abstracts")
            print(f"Starting to process {total_records} additional records for abstracts")
            
            # Process abstract records
            abstract_articles = self._process_records_with_threadpool(missing_abstract_records, "abstract")
            
            # Extract metadata and merge with dataframe
            abstract_info = []
            for article in abstract_articles:
                abstract_info.append(self.extract_metadata(article))
            abstract_df = pd.DataFrame(abstract_info)
            
            # Merge only the abstract column
            if not abstract_df.empty:
                abstract_df = abstract_df[['key', 'abstract']].dropna(subset=['abstract'])
                if not abstract_df.empty:
                    # Update abstracts in the dataframe
                    for _, row in abstract_df.iterrows():
                        df.loc[df['key'] == row['key'], 'abstract'] = row['abstract']
        
        self.completed_df = df
        return df
        
    def _process_records_with_threadpool(self, records, record_type):
        """Process records using ThreadPoolExecutor with progress tracking."""
        total_records = len(records)
        if total_records == 0:
            return []
            
        # Use a counter to track progress
        processed_count = 0
        articles = []
        
        # Define a callback function to update progress
        def process_result(future):
            nonlocal processed_count
            processed_count += 1
            remaining = total_records - processed_count
            if processed_count % 5 == 0 or remaining <= 5 or total_records < 10:  # Log every 5 records or when few remain
                logger.info(f"Processed {processed_count}/{total_records} {record_type} records. {remaining} remaining.")
                print(f"Processed {processed_count}/{total_records} {record_type} records. {remaining} remaining.")
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            # Submit all tasks and add the callback
            future_to_record = {executor.submit(self.get_soup, record): record for record in records}
            for future in future_to_record:
                future.add_done_callback(process_result)
            
            # Collect results as they complete
            for future in future_to_record:
                try:
                    articles.append(future.result())
                except Exception as e:
                    logger.error(f"Error processing {record_type} record: {e}")

        logger.info(f"Completed processing all {total_records} {record_type} records")
        print(f"Completed processing all {total_records} {record_type} records")
        
        return articles
