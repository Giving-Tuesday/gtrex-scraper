"""
pdf_extractor.py

Extracts metadata from PDF files using AI-based extraction.
"""


from gtrex_scraper.models import ExtractorResponse, FetcherResponse

from ..utils import extract_values_ai, has_value, is_empty_or_nan, setup_logger
from .base_extractor import BaseExtractor

logger = setup_logger(name=__name__)

class PDFExtractor(BaseExtractor):
    IO_BOUND = True

    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Check if this is a PDF that we can extract from.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            bool: True if this extractor can extract metadata, False otherwise
        """
        # Check if pdf_path was copied from FetcherResponse.metadata to article_metadata
        return has_value(fetcher_response.fetch_metadata.get("pdf_path"))

    async def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Extract metadata from the PDF.
        
        Args:
            fetcher_response: The response of the fetcher that obtained this data
            
        Returns:
            ExtractorResponse: A standardized response object with extracted metadata
        """
        try:
            # Get the pdf_path that was copied from FetcherResponse.metadata
            pdf_path = fetcher_response.fetch_metadata.get("pdf_path")
            if is_empty_or_nan(pdf_path):
                return self.create_response(errors=["No PDF path available"])
                
            logger.info(f"Extracting metadata from PDF: {pdf_path}")
            
            # Use AI-based extraction
            extracted_metadata = await extract_values_ai(
                input_data=pdf_path,
                input_type="pdf",
                model="gpt-4.1"
            )
            
            # Add source information
            if extracted_metadata:
                extracted_metadata["pdf_path_source"] = pdf_path
            
            return self.create_response(metadata=extracted_metadata)
                
        except Exception as e:
            logger.error(f"Error extracting from PDF {fetcher_response.article_metadata.get('pdf_path')}: {str(e)}")
            return self.create_response(errors=[f"Error extracting from PDF: {str(e)}"])
