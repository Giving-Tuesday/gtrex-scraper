"""
utils.py

Common utility functions and constants used throughout the scraper.
"""

import asyncio
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Union
from urllib.parse import quote, urlparse

import aiohttp
import numpy as np
import pandas as pd
from Levenshtein import jaro, jaro_winkler, ratio

# Define project directory and documents directory
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
DOCUMENTS_DIR = PROJECT_DIR / "documents"

# Ensure documents directory exists
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

# Browser impersonation options for curl_cffi
BROWSER_IMPERSONATIONS = [
    'chrome99', 'chrome100', 'chrome101', 'chrome104', 'chrome107', 
    'chrome110', 'chrome116', 'chrome119', 'chrome120', 'chrome123', 
    'chrome124', 'chrome131', 'chrome133a', 'chrome99_android', 
    'chrome131_android', 'edge99', 'edge101', 'safari15_3', 
    'safari15_5', 'safari17_0', 'safari17_2_ios', 'safari18_0', 
    'safari18_0_ios', 'firefox133', 'firefox135'
]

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

def extract_doi(text: str) -> Optional[str]:
    """
    Extract a DOI from a string using a regular expression.
    
    Args:
        text: The text to extract a DOI from
        
    Returns:
        Optional[str]: The extracted DOI or None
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

def arxiv_url_to_doi(arxiv_url: str) -> Optional[str]:
    """
    Convert an arXiv URL to a DOI URL.
    
    Args:
        arxiv_url: The arXiv URL to convert
        
    Returns:
        Optional[str]: The DOI URL or None
    """
    if not arxiv_url:
        return None
        
    match = re.search(r'arxiv\.org/(?:abs|pdf)/([\w\-/\.]+)', arxiv_url)
    if match:
        arxiv_id = match.group(1)
        return f'https://doi.org/10.48550/arXiv.{arxiv_id}'
    else:
        return None

def nature_url_to_doi(nature_url: str) -> Optional[str]:
    """
    Convert a Nature URL to a DOI URL.
    
    Args:
        nature_url: The Nature URL to convert
        
    Returns:
        Optional[str]: The DOI URL or None
    """
    if not nature_url:
        return None
        
    match = re.search(r"articles/([^\/\s\:\?\&\,\)]+)", nature_url)
    if match:
        nature_id = match.group(1)
        return f"https://doi.org/10.1038/{nature_id}"
    else:
        return None

def ssrn_url_to_doi(ssrn_url: str) -> Optional[str]:
    """
    Convert an SSRN URL to a DOI URL.
    
    Args:
        ssrn_url: The SSRN URL to convert
        
    Returns:
        Optional[str]: The DOI URL or None
    """
    if not ssrn_url:
        return None
        
    match = re.search(r"abstract[_]?id=(\d+)", ssrn_url)
    if match:
        abstract_id = match.group(1)
        return f"https://doi.org/10.2139/ssrn.{abstract_id}"
    else:
        return None

async def validate_dois(dois: List[str]) -> List[Dict]:
    """
    Validate a list of DOIs by checking if they resolve to a URL.
    
    Args:
        dois: List of DOIs to validate
        
    Returns:
        List[Dict]: List of dictionaries with validation results
    """
    async def is_valid_doi(session, doi: str) -> Dict:
        if not isinstance(doi, str):
            return {"doi": None, "valid": False, "error": None}

        url = doi if doi.startswith("https://") else f"https://doi.org/{doi}" 
        try:
            async with asyncio.Semaphore(10):
                async with asyncio.timeout(10):  # built-in timeout
                    async with session.get(url, allow_redirects=True) as response:
                        return {"doi": doi, "valid": bool(response.history), "error": None}
        except Exception as e:
            return {"doi": doi, "valid": False, "error": str(e)}

    async with aiohttp.ClientSession() as session:
        tasks = [is_valid_doi(session, doi) for doi in dois]
        return await asyncio.gather(*tasks)

def compare_text_similarity(text1: str, text2: str) -> Dict[str, float]:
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
    from titlecase import titlecase
    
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
    Clean a Google Scholar URL by removing problematic query parameters.
    
    Args:
        url: The URL to clean
        
    Returns:
        str: The cleaned URL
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
    
    Args:
        url: ResearchGate URL to clean
        
    Returns:
        str: Cleaned URL or the original URL if cleaning fails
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
        if hasattr(value, '__iter__') and not isinstance(value, (str, dict, bytes)):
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
    
    # Check for empty strings, lists, dicts, etc.
    if isinstance(value, (str, list, dict, tuple, set)) and not value:
        return True
        
    return False


def has_value(value):
    """
    Opposite of is_empty_or_nan - check if a value is not empty and not NaN.
    
    Args:
        value: Any value to check
        
    Returns:
        bool: True if the value has meaningful content, False otherwise
    """
    return not is_empty_or_nan(value)






def clean_url(url: str) -> str:
    """
    Clean a URL based on its domain, applying the appropriate cleaning function.
    
    Args:
        url: The URL to clean
        
    Returns:
        str: The cleaned URL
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
    
    # Create a defaultdict for the domain-to-cleaner mapping
    # The default is a function that returns the URL unchanged
    cleaners = defaultdict(lambda: lambda u: u)
    
    # Find the matching domain pattern and get its cleaner
    cleaner = next((func for pattern, func in domain_patterns.items() 
                   if pattern in domain), lambda u: u)
    
    # Apply the cleaner to the URL
    return cleaner(url)


def difference_dataframe(dict1, dict2):
#     differing_keys = [k for k in dict1.keys() & dict2.keys() if dict1[k] != dict2[k]]
    all_keys = set(dict1.keys()).union(dict2.keys())
    differing_keys = [k for k in all_keys if dict1.get(k) != dict2.get(k)]
    df = pd.DataFrame(
        {
            "df1": [dict1.get(k) for k in differing_keys],
            "df2": [dict2.get(k) for k in differing_keys]
        },
        index=differing_keys
    )
    df.index.name = "key"
    df = df.dropna(how='all', subset=['df1', 'df2'])
    only_in_dict1 = set(dict1.keys()) - set(dict2.keys())
    only_in_dict2 = set(dict2.keys()) - set(dict1.keys())
    print("Keys only in dict1:", only_in_dict1)
    print("Keys only in dict2:", only_in_dict2)
    return df