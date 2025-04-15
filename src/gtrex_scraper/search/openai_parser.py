"""
openai_parser.py

A utility class for parsing Google Scholar results using OpenAI's API.
This is an experimental feature for advanced metadata extraction from search results.
"""

import asyncio
import json
from typing import Dict, List, Optional
import openai
from bs4 import BeautifulSoup

class OpenAIParser:
    """
    A utility class for parsing Google Scholar results using OpenAI's API.
    This functionality is experimental and separated from the main scraper
    for modularity and future development.
    """
    
    def __init__(self, client=None, author_citation_id_pat=None):
        """
        Initialize the OpenAI parser.
        
        Args:
            client: An initialized OpenAI AsyncClient
            author_citation_id_pat: Regular expression pattern for extracting author citation IDs
        """
        self.client = client
        self.author_citation_id_pat = author_citation_id_pat
    
    async def parse_results(
        self, 
        results: BeautifulSoup, 
        model: str = "gpt-4"
    ) -> List[Dict]:
        """
        Parse Google Scholar results using OpenAI's structured output capabilities.
        
        Args:
            results: BeautifulSoup object containing search results
            model: OpenAI model to use for parsing
            
        Returns:
            List of dictionaries containing parsed results
        """
        tasks = [
            self._parse_single_result(result, model)
            for result in results.find_all("div", class_="gs_r gs_or gs_scl")
        ]
        
        parsed_results = await asyncio.gather(*tasks)
        return [result for result in parsed_results if result is not None]

    async def _parse_single_result(
        self, 
        article_div: BeautifulSoup, 
        model: str = "gpt-4"
    ) -> Optional[Dict]:
        """
        Parse a single Google Scholar result using OpenAI.
        
        Args:
            article_div: BeautifulSoup object containing a single result
            model: OpenAI model to use for parsing
            
        Returns:
            Optional[Dict]: Parsed result as a dictionary, or None if parsing failed
        """
        author_div = article_div.find("div", class_="gs_a")
        description_div = article_div.find("div", class_="gs_rs")
        
        # Extract author citation IDs
        author_info = []
        if author_div and self.author_citation_id_pat:
            for author_tag in author_div.find_all("a", href=True):
                if match := self.author_citation_id_pat.search(author_tag['href']):
                    author_info.append({
                        'name': author_tag.text,
                        'citation_id': match.group(1)
                    })
        
        content = f"""
Author Information:
{author_div.get_text() if author_div else ''}
Author Citation IDs: {json.dumps(author_info) if author_info else '[]'}

Description:
{description_div.get_text() if description_div else ''}
"""
        
        params = {
            "model": model,
            "messages": [
                {"role": "system", "content": """You are a scholarly article parser specialized in extracting author information from Google Scholar results.
From the provided author information and description text, extract:
1. Author names and their citation IDs (found in href attributes as "/citations?user=CITATION_ID&")
   - Example: from href="/citations?user=fK_zzqgAAAAJ&", extract "fK_zzqgAAAAJ"
2. Publication year (typically in parentheses)
3. Publication Journal (journal/conference name, typically after authors and before year)
4. Publisher (typically the last item in the description, after the year)"""},
                {"role": "user", "content": content}
            ],
            "functions": [{
                "name": "parse_scholar_result",
                "description": "Extract structured information from a Google Scholar result",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "authors": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string", "description": "Author's name"},
                                    "citation_id": {"type": "string", "description": "Author's Google Scholar citation ID (if available)"}
                                },
                                "required": ["name"]
                            },
                            "description": "List of authors"
                        },
                        "year": {"type": "integer", "description": "Year of publication"},
                        "publication_venue": {"type": "string", "description": "Journal, conference, or other publication venue"},
                        "publisher": {"type": "string", "description": "Publisher name, typically found at the end of the description"}
                    },
                    "required": ["authors", "year", "publication_venue", "publisher"]
                }
            }],
            "function_call": {"name": "parse_scholar_result"}
        }
        
        if model != "o1":
            params["temperature"] = 0
            
        try:
            response = await self.client.chat.completions.create(**params)
            if response.choices and response.choices[0].message.function_call:
                parsed = json.loads(response.choices[0].message.function_call.arguments)
                parsed['id'] = article_div.get('data-cid', '')
                return parsed
        except Exception as e:
            # Add logging here if needed
            return None
