"""
base_extractor.py

Defines an abstract base class for all extractor implementations.
An extractor is responsible for extracting metadata from content (e.g., HTML, JSON-LD, etc.).
"""

import functools
from abc import ABC, abstractmethod
from typing import Any

from gtrex_scraper.core.priorities import PRIORITY_OTHER_EXTRACTORS
from gtrex_scraper.models import ExtractorResponse, FetcherResponse
from gtrex_scraper.utils import format_exception


def handle_extractor_exceptions(extract_method):
    """
    Decorator for handling exceptions in extractor methods.
    Works with both synchronous and asynchronous extract methods.
    """
    import inspect
    
    @functools.wraps(extract_method)
    def wrapper(self, fetcher_response, *args, **kwargs):
        """Synchronous wrapper for handling exceptions in synchronous extract methods."""
        try:
            return extract_method(self, fetcher_response, *args, **kwargs)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            # Handle common parsing errors
            return self.create_response(
                fetcher_response=fetcher_response,
                metadata={},
                errors=[format_exception(e)]
            )
        except Exception as e:
            # Handle other exceptions
            return self.create_response(
                fetcher_response=fetcher_response,
                metadata={},
                errors=[format_exception(e)]
            )
    
    @functools.wraps(extract_method)
    async def async_wrapper(self, fetcher_response, *args, **kwargs):
        """Asynchronous wrapper for handling exceptions in asynchronous extract methods."""
        try:
            return await extract_method(self, fetcher_response, *args, **kwargs)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            # Handle common parsing errors
            return self.create_response(
                fetcher_response=fetcher_response,
                metadata={},
                errors=[format_exception(e)]
            )
        except Exception as e:
            # Handle other exceptions
            return self.create_response(
                fetcher_response=fetcher_response,
                metadata={},
                errors=[format_exception(e)]
            )
    
    # Check if the extract_method is a coroutine function (async def)
    if inspect.iscoroutinefunction(extract_method):
        return async_wrapper
    else:
        return wrapper

class BaseExtractor(ABC):
    """
    Abstract base class for extractors. Each extractor must implement:
      1. can_extract(url, content) -> bool
      2. extract(url, content) -> ExtractorResponse
    """
    IO_BOUND = False

    PRIORITY = PRIORITY_OTHER_EXTRACTORS

    @abstractmethod
    def can_extract(self, fetcher_response: FetcherResponse) -> bool:
        """
        Determines if this extractor can extract metadata from the given FetcherResponse.
        """
        pass

    @abstractmethod
    def extract(self, fetcher_response: FetcherResponse) -> ExtractorResponse:
        """
        Performs the actual metadata extraction from the FetcherResponse.
        Returns a standardized ExtractorResponse object.
        """
        pass

    def get_priority(self) -> int:
        """
        Get the priority level for this extractor.
        By default, returns the class-level PRIORITY value.
        """
        return self.PRIORITY
    
    @property
    def is_io_bound(self) -> bool:
        """
        Indicates whether this extractor is IO-bound.
        IO-bound extractors make network requests or access external resources.
        """
        return self.IO_BOUND
    
    def create_response(self, fetcher_response: FetcherResponse = None, metadata: dict[str, Any] = None, 
                    errors: list[dict[str, str]] = None, confidence: float = 1.0) -> ExtractorResponse:
        """
        Create a standardized ExtractorResponse object.
        
        Args:
            fetcher_response: The fetcher response that was processed
            metadata: The extracted metadata, or None if extraction failed
            errors: Any errors encountered during extraction
            confidence: Confidence in the extraction (0.0-1.0)
            
        Returns:
            ExtractorResponse: A standardized response object
        """
        # Initialize errors if not provided
        if errors is None:
            errors = []
        
        # Convert any string errors to the new dictionary format
        for i, error in enumerate(errors):
            if isinstance(error, str):
                errors[i] = {"GenericError": error}
        
        return ExtractorResponse(
            metadata=metadata or {},
            source=self.__class__.__name__,
            priority=self.get_priority(),
            confidence=confidence,
            errors=errors
        )
