import json
import re
from collections import defaultdict

ABSTRACT_EXTRACTORS = defaultdict(lambda: lambda soup: None, {
    "taylorfrancis.com": lambda soup: soup.find("div", class_="book-content").get_text(strip=True) if soup.find("div", class_="book-content") else None,
    "tandfonline.com": lambda soup: soup.find(id='abstract').parent.find('p').get_text(strip=True) if soup.find(id='abstract') else None,
    "guilfordjournals.com": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
    "link.springer.com": lambda soup: soup.find(id='Abs1').parent.get_text(strip=True) if soup.find(id='Abs1') else None,
    "journals.uchicago.edu": lambda soup: soup.find("div",class_='abstractSection').get_text(strip=True) if soup.find("div",class_='abstractSection') else None,
    "dx.plos.org": lambda soup: soup.find("div",class_='abstract-content').get_text(strip=True) if soup.find("div",class_='abstract-content') else None,
    "onlinelibrary.wiley.com": lambda soup: soup.find("section",class_='article-section__abstract').find("div").get_text(strip=True) if soup.find("section",class_='article-section__abstract') else None,
    "journal.frontiersin.org": lambda soup: soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract').find("p").get_text(strip=True) if soup.find("div",class_='JournalFullText').find("div",class_='JournalAbstract') else None,
    
})


KEYWORD_EXTRACTORS = defaultdict(lambda: lambda soup: None, {
    "taylorfrancis.com": lambda soup: json.loads(soup.find("script",type='application/ld+json').decode_contents())['genre'].split(",") if soup.find("script",type='application/ld+json') else None,
    "tandfonline.com": lambda soup: [keyword.string for keyword in soup.find("div",class_='hlFld-KeywordText').find_all("li")] if soup.find("div",class_='hlFld-KeywordText') else None,
    "link.springer.com": lambda soup: json.loads(soup.find("script",string=re.compile("window.dataLayer")).get_text(strip=True)[19:-1])[0]['Keywords'].split(", ") if soup.find("script",string=re.compile("window.dataLayer")) else None,
    "journals.uchicago.edu": lambda soup: soup.find('meta',{'name':'dc.Subject'})['content'].split("; ") if soup.find('meta',{'name':'dc.Subject'}) else None,
    "dx.plos.org": lambda soup: soup.find('meta',{'name':'keywords'})['content'].split(",") if soup.find('meta',{'name':'keywords'}) else None,
    "onlinelibrary.wiley.com": lambda soup: [keyword['content'] for keyword in soup.find_all("meta",{'name':'citation_keywords'})] if soup.find_all("meta",{'name':'citation_keywords'}) else None,
    "journal.frontiersin.org": lambda soup: soup.find('meta',{'name':'keywords'})['content'].split(",") if soup.find('meta',{'name':'keywords'}) else None,
})