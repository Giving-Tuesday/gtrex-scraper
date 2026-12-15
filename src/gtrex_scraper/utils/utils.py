"""
Common utility functions and constants used throughout the scraper.
"""

import asyncio
import base64
import inspect
import json
import math
import os
import re
import unicodedata
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import aiofiles
import httpx
import numpy as np
import openai
import pandas as pd
import pymupdf
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from Levenshtein import jaro, jaro_winkler, ratio
from pydantic import ValidationError
from titlecase import titlecase

from ..models import METADATA_EXTRACTION_SCHEMA, MetadataExtraction

pymupdf.TOOLS.mupdf_display_errors(False)

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent

BROWSER_IMPERSONATIONS = [
    'chrome99', 'chrome100', 'chrome101', 'chrome104', 'chrome107', 
    'chrome110', 'chrome116', 'chrome119', 'chrome120', 'chrome123', 
    'chrome124', 'chrome131', 'chrome133a', 'chrome99_android', 
    'chrome131_android', 'edge99', 'edge101', 'safari15_3', 
    'safari15_5', 'safari17_0', 'safari17_2_ios', 'safari18_0', 
    'safari18_0_ios', 'firefox133', 'firefox135'
]

def get_oxylabs_proxy() -> dict | None:
    """
    Get Oxylabs proxy configuration from environment variables.
    
    Returns:
        dict or None: Proxy configuration dictionary or None if credentials are not available
    """
    load_dotenv()
    OXYLABS_USERNAME = os.getenv('OXYLABS_USERNAME')
    OXYLABS_PASSWORD = os.getenv('OXYLABS_PASSWORD')

    if not OXYLABS_USERNAME or not OXYLABS_PASSWORD:
        return None

    http_proxy_dict = {
        "http": f"http://customer-{OXYLABS_USERNAME}-cc-ca:{OXYLABS_PASSWORD}@pr.oxylabs.io:7777",
        "https": f"http://customer-{OXYLABS_USERNAME}-cc-ca:{OXYLABS_PASSWORD}@pr.oxylabs.io:7777"
    }
    browser_proxy_dict = {
        "server": "http://pr.oxylabs.io:7777",
        "username": f"customer-{OXYLABS_USERNAME}-cc-ca",
        "password": OXYLABS_PASSWORD,
    }
    return {
        "http": http_proxy_dict,
        "browser": browser_proxy_dict
    }

def extract_domain(url: str) -> str:
    """
    Extract the domain from a URL.
    
    Args:
        url: A URL string
        
    Returns:
        str: The domain name without 'www.' prefix
    """
    if is_empty_or_nan(url):
        return np.nan
        
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        
        # Remove 'www.' prefix if present
        if domain.startswith("www."):
            domain = domain[4:]
            
        return domain
    except Exception:
        return ""

def url_host_matches(url: str, domain: str) -> bool:
    """
    Return True if the URL's host is `domain` or a subdomain of it.

    Compares the parsed hostname, not a substring of the URL, so
    "https://evil.com/?jstor.org" and "https://notjstor.org" do not match
    "jstor.org", while "https://www.jstor.org/stable/123" does.
    """
    if not isinstance(url, str):
        return False
    try:
        host = urlparse(url).hostname
    except ValueError:
        return False
    if not host:
        return False
    domain = domain.lower()
    return host == domain or host.endswith("." + domain)

def extract_doi(text: str) -> str | None:
    """
    Extract a DOI from a string using a regular expression.
    """
    if not isinstance(text, str):
        return None

    pattern = re.compile(
        r"""
        (10\.\d{4,}              # DOI prefix
        /
        (?![&\?@])              
        [^\s\?&@]*?             # greedy path (includes / if present)
        )
        (?=\.pdf|/pdf|/html|/full|[\?&@]|$)  # stop before these endings
        """, re.VERBOSE
    )

    match = pattern.search(text)
    if not match:
        return None

    doi = match.group(1)

    # Handle ISBNs in DOIs
    if "/978" in doi:
        base, rest = doi.split("/978", 1)
        rest = "978" + rest
        rest = rest.split("/", 1)[0]  # stop at first slash after ISBN
        return f"{base}/{rest}"

    return doi

def validate_doi_field(metadata: dict) -> dict:
    """
    Validate and clean the DOI field in metadata if present.
    Returns the metadata dict with validated DOI.
    """
    if 'doi' in metadata and has_value(metadata['doi']):
        # Use the existing extract_doi function to validate
        validated_doi = extract_doi(metadata['doi'])
        metadata['doi'] = validated_doi  # Will be None if invalid
    return metadata


def arxiv_url_to_doi(arxiv_url: str) -> str | None:
    """
    Convert an arXiv URL to a DOI URL.
    """
    if not arxiv_url:
        return None
        
    match = re.search(r'arxiv\.org/(?:abs|pdf)/([\w\-/\.]+)', arxiv_url)
    if match:
        arxiv_id = match.group(1)
        return f'https://doi.org/10.48550/arXiv.{arxiv_id}'
    else:
        return None

def nature_url_to_doi(nature_url: str) -> str | None:
    """
    Convert a Nature URL to a DOI URL.
    """
    if not nature_url:
        return None
        
    match = re.search(r"articles/([^\/\s\:\?\&\,\)]+)", nature_url)
    if match:
        nature_id = match.group(1)
        return f"https://doi.org/10.1038/{nature_id}"
    else:
        return None

def ssrn_url_to_doi(ssrn_url: str) -> str | None:
    """
    Convert an SSRN URL to a DOI URL.
    """
    if not ssrn_url:
        return None
        
    match = re.search(r"abstract[_]?id=(\d+)", ssrn_url)
    if match:
        abstract_id = match.group(1)
        return f"https://doi.org/10.2139/ssrn.{abstract_id}"
    else:
        return None

async def validate_dois(dois: list[str]) -> list[dict]:
    """
    Validate a list of DOIs by checking if they resolve to a URL.
    
    Args:
        dois: List of DOIs to validate
        
    Returns:
        List[Dict]: List of dictionaries with validation results
    """
    async def is_valid_doi(client, doi: str) -> dict:
        if not isinstance(doi, str):
            return {"doi": None, "valid": False, "error": None}

        url = doi if doi.startswith("https://") else f"https://doi.org/{doi}" 
        try:
            async with asyncio.Semaphore(10):
                response = await client.get(url, follow_redirects=True, timeout=10.0)
                return {"doi": doi, "valid": bool(response.history), "error": None}
        except Exception as e:
            return {"doi": doi, "valid": False, "error": str(e)}

    async with httpx.AsyncClient(follow_redirects=True) as client:
        tasks = [is_valid_doi(client, doi) for doi in dois]
        return await asyncio.gather(*tasks)
    
    
def compare_text_similarity(text1: str, text2: str) -> dict[str, float]:
    """
    Compare the similarity between two text strings using multiple methods.
    
    Args:
        text1: First text string
        text2: Second text string
        
    Returns:
        Dict[str, float]: Dictionary of similarity scores
    """
    if not isinstance(text1, str) or not isinstance(text2, str):
        return {
            'jaro': 0.0,
            'levenshtein': 0.0,
            'jaro_winkler': 0.0
        }
        
    return {
        'jaro': jaro(text1, text2),
        'levenshtein': ratio(text1, text2),
        'jaro_winkler': jaro_winkler(text1, text2)
    }

def compare_cols(df: pd.DataFrame, col_x: str, col_y: str) -> pd.DataFrame:
    """
    Compare two columns in a DataFrame using text similarity metrics.
    
    Args:
        df: The DataFrame to compare columns in
        col_x: The first column name
        col_y: The second column name
        
    Returns:
        pd.DataFrame: DataFrame with similarity scores
    """
    
    # Filter to rows where both columns have values and are different
    f = df[(df[col_x].notna()) & (df[col_y].notna()) & (df[col_x] != df[col_y])][[col_x, col_y]]
    if len(f) == 0:
        return pd.DataFrame(columns=[col_x, col_y, 'jaro', 'levenshtein', 'jaro_winkler', 'score_range'])
        
    # Apply titlecase to first column
    f[col_x] = f[col_x].map(titlecase)

    # Calculate similarity scores
    f['jaro'] = f.apply(lambda row: jaro(row[col_x], row[col_y]), axis=1)
    f['levenshtein'] = f.apply(lambda row: ratio(row[col_x], row[col_y]), axis=1)
    f['jaro_winkler'] = f.apply(lambda row: jaro_winkler(row[col_x], row[col_y]), axis=1)
    f['score_range'] = f[['jaro', 'levenshtein', 'jaro_winkler']].max(axis=1) - f[['jaro', 'levenshtein', 'jaro_winkler']].min(axis=1)
    
    # Lowercase both columns for readability
    f[col_x] = f[col_x].str.lower()
    f[col_y] = f[col_y].str.lower()
    
    return f

def clean_googlescholar_url(url: str) -> str:
    """
    Clean a Google Scholar URL by removing problematic query parameters that can trigger a CAPTCHA.
    """
    if not isinstance(url, str):
        return url
    elif not url.startswith("https://scholar.googleusercontent.com/scholar?q=cache"):
        return url
    else:
        # Remove query parameters that can trigger a CAPTCHA
        return url.split('scholar.google.com')[0] + 'scholar.google.com'


def clean_researchgate_url(url: str) -> str:
    """
    Clean a ResearchGate URL by extracting and standardizing the publication ID.
    """
    if not isinstance(url, str):
        return url
    match = re.search(r"researchgate\.net.*/publication/(\d+)", url)
    if match:
        return f"https://www.researchgate.net/publication/{match.group(1)}"
    return url


def find_largest_json_dict(s: str) -> str:
    """
    Find the largest JSON dictionary in a string.
    
    This function scans through a string and identifies the largest JSON dictionary
    by tracking opening and closing braces. It's useful for extracting JSON data
    from strings that may contain other content, such as JavaScript code or HTML.
    
    Args:
        s: The string to search
            
    Returns:
        str: The largest JSON dictionary as a string
    """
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

def normalize(s: str) -> str:
    # 1) Unicode normalize to decomposed form
    s = unicodedata.normalize('NFD', s)
    # 2) Remove diacritical marks (optional)
    s = ''.join(ch for ch in s if unicodedata.category(ch) != 'Mn')
    # 3) Case‑fold (more aggressive than lower())
    s = s.casefold()
    # 4 Remove HTML tags
    s = re.sub(r'<.*?>', '', s)
    # 5) Remove punctuation (optional—tweak the regex as you like)
    s = re.sub(r'[^\w\s]', ' ', s)
    # 6) Collapse all whitespace to single spaces
    s = re.sub(r'\s+', ' ', s)
    # 7) Strip ends
    
    return s.strip()


def is_empty_or_nan(value):
    """
    Check if a value is empty (None, empty string, empty list) or NaN.
    
    Args:
        value: Any value to check
        
    Returns:
        bool: True if the value is empty or NaN, False otherwise
    """
    # Handle array-like objects
    try:
        if hasattr(value, '__iter__') and not isinstance(value, str | dict | bytes):
            if len(value) == 0:
                return True
            return pd.isna(value).all()
    except (TypeError, ValueError, AttributeError):
        # These exceptions can occur when:
        # - TypeError: Operations not supported for this type
        # - ValueError: Truth value of array is ambiguous
        # - AttributeError: Object doesn't have expected attributes/methods
        pass
    
    # Original logic
    if pd.isna(value):  # This handles np.nan, pd.NA, None, etc.
        return True
    
    if isinstance(value, dict):
        if not value:
            return True
        return all(is_empty_or_nan(v) for v in value.values())

    if isinstance(value, tuple):
        if len(value) == 0:
            return True
        return all(is_empty_or_nan(v) for v in value)

    if isinstance(value, str | list | set) and not value:
        return True        
    return False


def has_value(value):
    return not is_empty_or_nan(value)


def clean_url(url: str) -> str:
    """
    Clean a URL based on its domain, applying the appropriate cleaning function.
    """
    if not isinstance(url, str) or not url:
        return url
        
    domain = extract_domain(url)
    
    # Set up domain patterns and their corresponding cleaning functions
    domain_patterns = {
        "scholar.google": clean_googlescholar_url,
        "researchgate.net": clean_researchgate_url,
        "arxiv.org": lambda u: arxiv_url_to_doi(u) or u,
        "nature.com": lambda u: nature_url_to_doi(u) or u,
        "ssrn.com": lambda u: ssrn_url_to_doi(u) or u,
    }
    
    # Find the matching domain pattern and get its cleaner
    cleaner = next((func for pattern, func in domain_patterns.items() 
                   if pattern in domain), lambda u: u)
    
    return cleaner(url)


def difference_dataframe(dict1, dict2, output_key_difference=False, dict1name=None, dict2name=None) -> pd.DataFrame:
    all_keys = set(dict1.keys()).union(dict2.keys())
    differing_keys = [k for k in all_keys if dict1.get(k) != dict2.get(k)]
    df = pd.DataFrame(
        {
            dict1name or "df1": [dict1.get(k) for k in differing_keys], 
            dict2name or "df2": [dict2.get(k) for k in differing_keys]
        },
        index=differing_keys
    )
    df.index.name = "key"
    df = df.dropna(how='all', subset=[dict1name or "df1", dict2name or "df2"])
    only_in_dict1 = set(dict1.keys()) - set(dict2.keys())
    only_in_dict2 = set(dict2.keys()) - set(dict1.keys())
    if output_key_difference:
        print("Keys in dict1 but not in dict2:", only_in_dict1)
        print("Keys in dict2 but not in dict1:", only_in_dict2)
    return df


async def match_schema_ai(input_data: dict | str, model='o4-mini'):
    load_dotenv()
    client = openai.AsyncOpenAI()
    if isinstance(input_data, dict):
        content = json.dumps(input_data)
        system_content = (
            "You are an expert in metadata schema matching. "
            "You will be given a structured dataset as a JSON object. "
            "Your job is to identify, for each field in the target schema, the key path "
            "in the input data where the corresponding value can be found. "
            "Return these key paths using dot notation for nested fields. "
            "If a field is not found, return null. "
            "Do not extract values—only the keys that would lead to those values."
        )
    elif isinstance(input_data, str):
        content = input_data
        system_content = (
            "You are an expert in HTML parsing and schema matching. "
            "You will be given raw HTML content. "
            "Your task is to generate the Python code (using BeautifulSoup syntax) "
            "that would extract the correct value for each field in the schema provided. "
            "Use BeautifulSoup commands like soup.find(), soup.find_all(), soup.select_one(), etc. "
            "Return the **Python code string** that would retrieve the value (not the value itself). "
            "If the field is not found in the HTML, return null. "
            "Assume that the BeautifulSoup object is already created and available as `soup`."
        )
    else:
        raise ValueError("Input must be either a dict (JSON) or a str (HTML).")

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": content}
    ]

    response = await client.responses.create(
        model=model,
        input=messages,
        text=METADATA_EXTRACTION_SCHEMA
    )
    try:
        MetadataExtraction.model_validate(json.loads(response.output_text))
        return json.loads(response.output_text)
    except ValidationError as e:
        print(f"Validation error: {e}")
        raise


async def classify_row(client, row, semaphore, model='o4-mini'):

    CLASSIFICATION_PROMPT = "**Steps**\n\n1. **Review the Title and Abstract**  \n   Read the title and abstract carefully to understand the article’s focus.\n\n2. **Apply Classification Criteria**  \n   - **In Scope:** The article discusses generosity, philanthropy, charitable giving, volunteering, or nonprofit/social‑sector insights (e.g., donation patterns, volunteer engagement, social impact of nonprofits).  \n   - **Out of Scope:** The article does not meaningfully relate to the above topics (e.g., technology, medicine, business unrelated to giving; promotional content for commercial products/services).\n\n3. **Determine Final Classification**  \n   Conclude with either \"In Scope\" or \"Out of Scope\"\n\n---\n\n**Output Format**\n\n- **Final Classification:** “In Scope” or “Out of Scope”\n\n---\n\n**Examples**\n\n**Example 1**  \n- **Title:** “Volunteerism and Social Capital in Urban Communities”  \n- **Abstract:** “This study examines how volunteer engagement in city neighborhoods contributes to building social trust and networks. Findings indicate that higher volunteer participation is correlated with greater civic cohesion and charitable activities within communities.”  \n- **Final Classification:** In Scope\n\n**Example 2**  \n- **Title:** “Advances in Quantum Computing Algorithms for Data Encryption”  \n- **Abstract:** “We propose a novel quantum algorithm that significantly improves data encryption speed and security. The paper discusses computational complexity and provides simulation results outperforming classical algorithms.”  \n- **Final Classification:** Out of Scope\n\n**Example 3**  \n- **Title:** “Corporate Social Responsibility and Employee Giving: A Case Study of Workplace Donation Programs”  \n- **Abstract:** “This article explores how a company’s CSR initiatives, specifically workplace giving campaigns and donation matching, affect employee engagement. Through surveys and interviews, it analyzes the increase in charitable contributions and the motivational factors for employees when employers actively support philanthropy.”  \n- **Final Classification:** In Scope\n\n**Example 4**  ss\n- **Title:** “What explains ‘generosity’ in the public financing of high‑tech drugs? An empirical investigation of 25 OECD countries and 11 controversial drugs”  \n- **Abstract:** “In times of increasing cost pressures, public healthcare systems in OECD countries face the question of whether and to which extent new high‑tech drugs are to be financed within their public healthcare systems. Systematic empirical research that explains across‑country variation in these decisions is, however, almost non‑existent. We analyse an original dataset that contains coverage decisions for 11 controversial drugs in 25 OECD countries using multilevel modelling. Our results indicate that the ‘generosity’ with which controversial new drugs are publicly financed is unrelated to a country’s wealth and general expenditure levels for healthcare. However, healthcare systems financed through social insurance contributions tend to be more generous than tax‑financed ones. Moreover, we uncover evidence suggesting that the institutional characteristics of the decision‑making process matter systematically for decisions on whether to finance controversial drugs.”  \n- **Final Classification:** Out of Scope\n\n#Notes\n\n- The scope may be defined by specific keywords, fields of study, or themes. Adapt the classification criteria accordingly.\n- Consider variations or synonyms in language that may imply relevance to the scope even if the exact keywords are not used.\n\n\nRemember: ONLY output either \"In Scope\" or \"Out of Scope\""
    async with semaphore:
        response = await client.responses.create(
            model=model,
            input=[
                {"role": "developer", "content": CLASSIFICATION_PROMPT},
                {"role": "user", "content": f"Title: {row['title']}\nAbstract: {row['abstractNote']}"},
            ],
            text={
                "format": {
                "type": "json_schema",
                "name": "scope_classification",
                "schema": {
                    "type": "object",
                    "properties": {
                        "in_scope": { "type": "boolean" }
                    },
                    "required": ["in_scope"],
                    "additionalProperties": False
                },
                "strict": True,
            }
        }
        )
        return json.loads(response.output_text)


async def classify_all_rows(df, model='o4-mini'):
    semaphore = asyncio.Semaphore(20)
    client = openai.AsyncOpenAI()
    tasks = [classify_row(client, row, semaphore, model=model) for _, row in df.iterrows()]
    return await asyncio.gather(*tasks)

def get_first_20percent_of_pages(html: str) -> str:
    soup = BeautifulSoup(html, 'lxml')
    anchors = soup.find_all('a', {'name': True}, string=re.compile(r'Page \d+'))
    total_pages = max([int(a['name']) for a in anchors]) if anchors else 0
    stop_page = min(20, max(2, math.ceil(total_pages * 0.2)))
    stop_tag = soup.find('a', {'name': str(stop_page)})
    return str(soup).split(str(stop_tag))[0] + str(stop_tag)


async def get_first_20percent_text(pdf_path: str) -> str:
    def _read_pdf():
        doc = pymupdf.open(pdf_path)
        end_page = min(20, max(1, math.ceil(len(doc) * 0.2)))
        return '\n'.join(doc[i].get_text() for i in range(end_page))
    
    return await asyncio.to_thread(_read_pdf)


async def encode_image(image_path: str) -> str:
    async with aiofiles.open(image_path, 'rb') as f:
        content = await f.read()
        return base64.b64encode(content).decode('utf-8')
    

async def extract_values_ai(input_data: str, input_type: Literal['html', 'image', 'pdf'] = 'html', model: str = 'o4-mini'):

    load_dotenv()
    client = openai.AsyncOpenAI()

    template = (
        'You are an expert in {domain} parsing. '
        'You will be given {input_desc}. '
        'Your task is to extract the actual values for each field in the target schema. '
        'Return a JSON object matching the schema, with each key set to the extracted string (or null if not found).'
    )
    mappings = {
        'html': {
            'domain': 'HTML',
            'desc': 'the first 20% of HTML content by pages',
            'payload': get_first_20percent_of_pages
        },
        'image': {
            'domain': 'image',
            'desc': 'an image of an article’s first page',
            'payload': lambda path: [
                {'type': 'input_text', 'text': 'Here is the image:'},
                {'type': 'input_image', 'image_url': f'data:image/jpeg;base64,{encode_image(path)}'}
            ]
        },
        'pdf': {
            'domain': 'PDF',
            'desc': 'the first few pages (20%) of an article PDF’s text',
            'payload': get_first_20percent_text
        }
    }
    info = mappings.get(input_type)
    if not info:
        raise ValueError(f'Unsupported input_type: {input_type}')


    system_content = template.format(domain=info['domain'], input_desc=info['desc'])
    payload_func = info['payload']
    if inspect.iscoroutinefunction(payload_func):
        user_payload = await payload_func(input_data)
    else:
        user_payload = payload_func(input_data)

    messages = [
        {'role': 'system', 'content': system_content},
        {'role': 'user', 'content': user_payload},
    ]

    response = await client.responses.create(
        model=model,
        input=messages,
        text=METADATA_EXTRACTION_SCHEMA
    )
    try:
        MetadataExtraction.model_validate(json.loads(response.output_text))
        return json.loads(response.output_text)
    except ValidationError as e:
        print(f"Validation error: {e}")
        raise


def format_exception(exc: Exception) -> dict[str, str]:
    """Convert an exception to a standardized error dictionary format."""
    error_type = type(exc).__name__
    error_message = str(exc)
    return {error_type: error_message}