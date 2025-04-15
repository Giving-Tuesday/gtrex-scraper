"""
pdf_fetcher.py

Fetches PDF content and saves it to the documents directory.
Can extract text content from PDFs for further processing.
"""

import aiohttp

from ..utils.logging_setup import setup_logger
from ..utils.utils import DOCUMENTS_DIR
from .base_fetcher import BaseFetcher

logger = setup_logger(name=__name__)

class PDFFetcher(BaseFetcher):
    def __init__(self, documents_dir=None):
        """
        Initialize the PDF fetcher.
        
        Args:
            documents_dir: Directory to save PDFs to (defaults to DOCUMENTS_DIR)
        """
        self.documents_dir = documents_dir or DOCUMENTS_DIR
        
    def can_fetch(self, article_info) -> bool:
        """
        Determine if this fetcher should be used for the given article.
        We use PDFFetcher for URLs that point directly to PDFs.
        
        Args:
            article_info: Dictionary with article information
            
        Returns:
            bool: True if this fetcher should be used
        """
        url = article_info.get("url", "")
        pdf_url = article_info.get("pdf_url", "")
        
        # Check if either URL ends with .pdf
        return url.lower().endswith('.pdf') or pdf_url.lower().endswith('.pdf')

    async def fetch(self, url: str):
        """
        Fetch PDF content and save it to the documents directory.
        
        Args:
            url: The URL to fetch
            
        Returns:
            dict: Dictionary containing PDF information
        """
        try:
            # Create documents directory if it doesn't exist
            self.documents_dir.mkdir(parents=True, exist_ok=True)
            
            # Generate a filename based on the URL
            filename = url.split('/')[-1]
            if not filename.lower().endswith('.pdf'):
                filename = f"{filename.replace('.', '_')}.pdf"
                
            filepath = self.documents_dir / filename
            
            # Fetch the PDF content
            async with aiohttp.ClientSession() as session:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36",
                }
                async with session.get(url, headers=headers) as response:
                    if response.status != 200:
                        logger.error(f"Failed to fetch PDF from {url}: {response.status}")
                        return None
                        
                    # Save the PDF content
                    pdf_content = await response.read()
                    with open(filepath, 'wb') as f:
                        f.write(pdf_content)
                    
                    # Extract text content from the PDF
                    text_content = self._extract_text_from_pdf(pdf_content)
                    
                    return {
                        "pdf_path": str(filepath),
                        "pdf_content": pdf_content,
                        "text_content": text_content
                    }
        except Exception as e:
            logger.error(f"Error fetching PDF from {url}: {e}")
            return None