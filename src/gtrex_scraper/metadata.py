import asyncio
import json
import logging
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import curl_cffi.requests as curl_requests
import pandas as pd
import requests
from bs4 import BeautifulSoup
from patchright.async_api import async_playwright

# Set up logging
logging.basicConfig(
    filename='scraper.log',
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('MetadataExtractor')


class MetadataExtractor:

    @staticmethod
    async def click_verify(page):
        async def is_turnstile():
            return await page.title() == 'Just a moment...'

        if not await is_turnstile():
            logger.info("✅ No CAPTCHA")
            return

        logger.warning("⚠️ CAPTCHA detected, reloading once...")
        await page.reload(wait_until='domcontentloaded')
        await asyncio.sleep(1)

        if not await is_turnstile():
            logger.info("✅ CAPTCHA gone after reload")
            return

        logger.warning("🔐 Still CAPTCHA — attempting to solve...")

        # Try to find the Turnstile iframe
        turnstile_frame = None
        try:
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
            async with page.expect_navigation(wait_until='domcontentloaded'):
                await turnstile_frame.click("input[type='checkbox']")
            
            if not turnstile_frame:
                logger.warning("No Turnstile iframe found, trying to proceed anyway")
                return
    
            if await is_turnstile():
                logger.warning("Still on CAPTCHA page after attempts")
            else:
                logger.info("✅ CAPTCHA solved successfully")
                
        except Exception as e:
            logger.error(f"Error during CAPTCHA solving: {e}")

    @staticmethod
    async def _fetch_with_playwright(url):
        p = await async_playwright().start()
        try:
            browser = await p.chromium.launch(headless=False, channel="chrome")
            try:
                page = await browser.new_page()
                await page.goto(url, wait_until="domcontentloaded")
                await MetadataExtractor.click_verify(page)
                await page.wait_for_selector("div.page-body.pagefulltext", timeout=15000)
                content = await page.content()
                return content
            finally:
                await browser.close()
        finally:
            await p.stop()

    @staticmethod
    def _use_playwright(url, key, domain):
        try:
            # Create a new event loop for this thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            content = loop.run_until_complete(MetadataExtractor._fetch_with_playwright(url))
            return {"key": key, "domain": domain, "soup": BeautifulSoup(content, 'lxml'), "fail": False}
        except Exception as e:
            logger.error(f"Error fetching {url} with Playwright: {e}")
            return {"key": key, "domain": domain, "soup": BeautifulSoup(), "fail": True}

    @staticmethod
    def get_soup(record):
        # Check if the domain is tandfonline.com
        if record["domain"] == "tandfonline.com":
            # Use patchright for tandfonline.com
            return MetadataExtractor._use_playwright(record["url"], record["key"], record["domain"])
        
        # Original implementation for other domains
        headers = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',}
        response = requests.get(record["url"], headers=headers)
        if response.status_code != 200:
            response = curl_requests.get(record["url"], impersonate='safari', headers=headers)
            # If curl_requests returns a 403, use patchright
            if response.status_code == 403:
                logger.info(f"Got 403 from curl_requests for {record['url']}, trying with Playwright")
                return MetadataExtractor._use_playwright(record["url"], record["key"], record["domain"])
            elif response.status_code != 200:
                return {"key": record["key"], "domain": record["domain"], "soup": BeautifulSoup(), "fail": True}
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


    ABSTRACT_EXTRACTORS = defaultdict(lambda: lambda soup: None, {
        "taylorfrancis.com": lambda soup: soup.find("div", class_="book-content").get_text(strip=True) if soup.find("div", class_="book-content") else None,
        "tandfonline.com": lambda soup: soup.find(id='abstract').parent.find('p').get_text(strip=True) if soup.find(id='abstract') else None,
        "guilfordjournals.com": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "link.springer.com": lambda soup: soup.find(id='Abs1').parent.get_text(strip=True) if soup.find(id='Abs1') else None,
        "journals.uchicago.edu": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "dx.plos.org": lambda soup: soup.find("div",class_='abstract-content').get_text(strip=True) if soup.find("div",class_='abstract-content') else None,
        "onlinelibrary.wiley.com": lambda soup: soup.find("section",class_='article-section__abstract').find("div").get_text(strip=True) if soup.find("section",class_='article-section__abstract') else None,
        "journal.frontiersin.org": lambda soup: soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract').find("p").get_text(strip=True) if soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract') else None,
        "frontiersin.org": lambda soup: soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract').find("p").get_text(strip=True) if soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract') else None,
        "healthaffairs.org": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "emerald.com": lambda soup: soup.find("section",id='abstract').get_text(strip=True) if soup.find("section",id='abstract') else None,
        "degruyter.com": lambda soup: soup.find("h3",string='About this book').parent.get_text(strip=True) if soup.find("h3",string='About this book') else None,
        "journals.aom.org": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
        "sciencedirect.com": lambda soup: soup.find("div",id='abstracts').get_text(strip=True) if soup.find("div",id='abstracts') else None,
    })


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
        "sciencedirect.com": lambda soup: [keyword.get_text() for keyword in soup.find_all('div',class_='keyword')] if soup.find_all('div',class_='keyword') else None
    })

    def __init__(self):
        pass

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
