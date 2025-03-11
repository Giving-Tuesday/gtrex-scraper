import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import curl_cffi.requests as curl_requests
import pandas as pd
import requests
from bs4 import BeautifulSoup


class MetadataExtractor:

    @staticmethod
    def get_soup(record):
        headers = {'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',}
        response = requests.get(record["url"], headers=headers)
        if response.status_code != 200:
            response = curl_requests.get(record["url"],impersonate='safari',headers=headers)
            if response.status_code != 200:
                return {"key": record["key"], "domain" : record["domain"], "soup": BeautifulSoup(), "fail": True}
        return {"key": record["key"], "domain" : record["domain"], "soup": BeautifulSoup(response.text,'lxml'), "fail": False}
    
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
        

    def fetch_incomplete_rows(self,df):
        df = df.copy()
        self.original_df = df
        abstract_records = df[(df['domain'].isin(MetadataExtractor.ABSTRACT_EXTRACTORS)) & (df['abstractNote'].isna())].to_dict(orient='records')
        keyword_records = df[(df['domain'].isin(MetadataExtractor.KEYWORD_EXTRACTORS)) & (df['tags'].isna())].to_dict(orient='records')

        with ThreadPoolExecutor(max_workers=5) as executor:
            articles = list(executor.map(self.get_soup, keyword_records))

        article_info = []
        for article in articles:
            article_info.append(self.extract_metadata(article))
        abstract_keyword_df = pd.DataFrame(article_info)

        df = df.merge(abstract_keyword_df,on=['key'],how='left')
        df['abstract'] = df['abstract'].combine_first(df.pop('abstractNote'))
        df['keywords'] = df['keywords'].combine_first(df.pop("tags"))

        self.completed_df = df
        return df