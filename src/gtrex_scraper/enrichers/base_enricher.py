"""
base_enricher.py

Defines an abstract base class for all enricher implementations.
An enricher is responsible for enriching metadata with additional
information from external sources (e.g., Crossref, OpenAlex, etc.).
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Any

import httpx

from gtrex_scraper.models import EnricherResponse
from gtrex_scraper.utils import (
    get_oxylabs_proxy,
    is_empty_or_nan,
    setup_logger,
    user_agent,
)

logger = setup_logger(__name__)

class BaseEnricher(ABC):
    """Base class for all enrichers that fetch metadata from external sources."""
    PRIORITY = 70    
    MAX_BATCH_SIZE = 1  # Default maximum batch size if not specified in subclass
    USER_AGENT = user_agent
    
    def __init__(self):
        """Initialize common enricher properties."""
        self.stats = {'total_enriched': 0, 'fields_enriched': {}}
        self.cache = {}  # Simple cache indexed by identifier
        
        self.HEADERS = {"User-Agent":self.USER_AGENT.random}

    @abstractmethod
    def can_enrich(self, metadata: dict[str, Any]) -> bool:
        """
        Determines if this enricher can enrich the given metadata.
        For example, a DOI-based enricher might check if the metadata
        contains a DOI field.
        
        Args:
            metadata: The metadata to check
            
        Returns:
            bool: True if this enricher can enrich the metadata, False otherwise
        """
        pass

    @abstractmethod
    def _extract_identifiers(self, metadata: dict[str, Any]) -> list[str]:
        """
        Extract identifiers needed for enrichment from metadata.
        
        Args:
            metadata: The metadata to extract identifiers from
            
        Returns:
            List[str]: The extracted identifiers
        """
        pass
    
    @abstractmethod
    def _build_api_url(self, identifiers: list[str]) -> str:
        """
        Build the API URL for the given identifiers.
        
        Args:
            identifiers: List of identifiers to include in the URL
            
        Returns:
            str: The complete URL for the API request
        """
        pass
    
    @abstractmethod
    def _parse_api_response(self, response: Any) -> list[dict[str, Any]]:
        """
        Parse the API response into a list of items.
        
        Args:
            response: The API response data
            
        Returns:
            List[Dict[str, Any]]: List of parsed items from the response
        """
        pass
    
    @abstractmethod
    def _transform_to_metadata(self, api_data: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Transform API data to standard metadata format.
        
        Args:
            api_data: The data from the API
            
        Returns:
            Dict[str, Any]: The transformed metadata
        """
        pass
    
    def _extract_id_from_item(self, item: dict[str, Any]) -> str | None:
        """
        Extract identifier from an API data item.
        
        Args:
            item: API data item
            
        Returns:
            Optional[str]: The extracted identifier or None
        """
        # Default implementation, should be overridden by subclasses
        return None
    
    async def _make_api_request(self, url: str, params=None, max_retries=5, base_delay=1) -> Any:
        """
        Make an API request with retry logic.
        
        Args:
            url: The URL to request
            params: Optional query parameters
            max_retries: Maximum number of retry attempts
            base_delay: Base delay between retries (will be exponentially increased)
            
        Returns:
            Any: The parsed JSON response or None if the request failed
        """
        retries = 0
        async with httpx.AsyncClient(follow_redirects=True) as client:
            while retries <= max_retries:
                try:
                    response = await client.get(url, params=params, headers=self.HEADERS)
                    if response.status_code == 429:
                        retry_after = int(response.headers.get("Retry-After", retries + 1))
                        delay = max(base_delay * (2**retries), retry_after)
                        await asyncio.sleep(delay)
                        retries += 1
                        continue
                    
                    if response.status_code == 200:
                        return response.json()
                    
                    return None
                except Exception as e:
                    logger.error(f"API request error for URL: {url} - {e} (attempt {retries + 1})")
                    delay = base_delay * (2**retries)
                    await asyncio.sleep(delay)
                    retries += 1
            
            return None
    
    async def fetch_data(self, identifiers: str | list[str], use_cache=True) -> list[dict[str, Any]]:
        """
        Fetch data for the given identifiers.
        
        This is the main method for fetching data, handling both
        single and batch requests, with optional caching.
        
        Args:
            identifiers: Single identifier or list of identifiers
            use_cache: Whether to check the cache before fetching
            
        Returns:
            List[Dict[str, Any]]: List of data items from the source
        """
        # Handle empty input
        if not identifiers:
            return []
                
        # Ensure identifiers is a list
        if not isinstance(identifiers, list):
            identifiers = [identifiers]
        
        # Check cache
        results, to_fetch = self._check_cache(identifiers, use_cache)
                
        # If everything was in cache, return results
        if not to_fetch:
            return results
                
        # Process in batches if needed
        batch_size = getattr(self, 'MAX_BATCH_SIZE', 100)
        for i in range(0, len(to_fetch), batch_size):
            batch = to_fetch[i:i+batch_size]
                
            # Build URL and make request
            url = self._build_api_url(batch)
            response = await self._make_api_request(url)
                
            # Parse response
            items = self._parse_api_response(response)

            found_ids = set()
            
            # Update cache and results
            for item in items:
                id = self._extract_id_from_item(item)
                if id:
                    self.cache[id.lower() if isinstance(id, str) else id] = item
                    results.append(item)
                    found_ids.add(id.lower() if isinstance(id, str) else id)
    
        # Cache "not found" results with empty dict or None
            for id in batch:
                norm_id = id.lower() if isinstance(id, str) else id
                if norm_id not in found_ids and norm_id not in self.cache:
                    self.cache[norm_id] = None  # or {} if you prefer
        
            # Add delay between batches
            if i + batch_size < len(to_fetch):
                await asyncio.sleep(1)
            
        return results
    
    async def enrich(self, metadata: dict[str, Any]) -> EnricherResponse:
        """
        Enrich the given metadata.
        
        Args:
            metadata: The metadata to enrich
            
        Returns:
            EnricherResponse: The enriched metadata response or empty response if enrichment failed
        """
        try:
            # Extract identifiers
            identifiers = [id.lower() if isinstance(id, str) else id for id in set(self._extract_identifiers(metadata))]
            if not identifiers:
                return self.create_response(errors=["No identifiers found for enrichment"])
            
            # Fetch data
            api_data = await self.fetch_data(identifiers)
            if not api_data:
                return self.create_response(errors=["No data returned from API"])
            
            # Transform to metadata
            enriched = self._transform_to_metadata(api_data)
            
            # Update stats
            self._update_stats(metadata, enriched)
            
            return self.create_response(
                metadata=enriched,
                confidence=1.0
            )
        except Exception as e:
            return self.create_response(
                errors=[f"Error enriching with {self.__class__.__name__}: {str(e)}"]
            )

    def _update_stats(self, original_metadata: dict[str, Any], enriched_metadata: dict[str, Any]) -> None:
        """
        Update enrichment statistics based on what was enriched.
        
        Args:
            original_metadata: The original metadata before enrichment
            enriched_metadata: The metadata after enrichment
        """
        enriched_fields = 0
        field_counts = {}
        
        # Check each field to see if it was enriched
        for key, value in enriched_metadata.items():
            if key not in original_metadata or not original_metadata[key]:
                if value:
                    enriched_fields += 1
                    field_counts[key] = field_counts.get(key, 0) + 1
                    
        # Update the statistics
        self.stats['total_enriched'] += enriched_fields
        for key, count in field_counts.items():
            self.stats['fields_enriched'][key] = self.stats['fields_enriched'].get(key, 0) + count
    
    def _merge_metadata(self, base_metadata: dict[str, Any], new_metadata: dict[str, Any], 
                        preferred_fields: dict[str, bool] = None) -> dict[str, Any]:
        """
        Merge new metadata fields into the base metadata.
        
        Args:
            base_metadata: The existing metadata dictionary
            new_metadata: New metadata from the enricher
            preferred_fields: Dictionary of fields to prefer from this enricher
            
        Returns:
            Dict[str, Any]: The merged metadata dictionary
        """
        merged = dict(base_metadata)  # Make a copy
        
        # Process each field in the new metadata
        for key, value in new_metadata.items():
            if is_empty_or_nan(value):
                continue
                
            # Add the new value if:
            # 1. The field doesn't exist in the base metadata
            # 2. The base metadata field is empty
            # 3. This field is in the preferred_fields list
            if (key not in merged or 
                is_empty_or_nan(merged[key]) or 
                (preferred_fields and preferred_fields.get(key, False))):
                merged[key] = value
        
        return merged
    
    def normalize_doi(self, doi):
        """
        Normalize a DOI by removing prefixes and standardizing format.
        
        Args:
            doi: DOI to normalize
            
        Returns:
            Normalized DOI
        """
        if not doi or not isinstance(doi, str):
            return doi
            
        # Remove common prefixes
        prefixes = ["https://doi.org/", "http://doi.org/", "doi:"]
        for prefix in prefixes:
            if doi.startswith(prefix):
                doi = doi[len(prefix):]
                
        return doi


    async def _sequential_fetch_data(self, identifiers, use_cache=True, delay=0.5, use_proxy=False):
        """
        Fetch data sequentially for APIs that can only process one identifier at a time.
        If use_proxy is True, will fetch in parallel using proxies instead.
        
        Args:
            identifiers: Single identifier or list of identifiers
            use_cache: Whether to check the cache before fetching
            delay: Delay between requests in seconds (only used when not using proxies)
            use_proxy: Whether to use proxies for parallel fetching
            
        Returns:
            List of data items from the source
        """
        # Handle empty input
        if not identifiers:
            return []
            
        # Ensure identifiers is a list
        if not isinstance(identifiers, list):
            identifiers = [identifiers]
        
        # Check cache
        results, to_fetch = self._check_cache(identifiers, use_cache)
            
        # If everything was in cache, return results
        if not to_fetch:
            return results
        
        # If use_proxy is True, fetch in parallel using proxies
        if use_proxy:
            # Get proxies from utils
            proxies = get_oxylabs_proxy()
            if proxies:
                async with httpx.AsyncClient(
                    headers={**self.HEADERS, **{'Connection': 'close'}},
                    proxy=proxies['http']['http'],
                    follow_redirects=True
                ) as client:
                    tasks = []
                    for identifier in to_fetch:
                        # Build URL for this identifier
                        url = self._build_api_url([identifier])
                        if url:
                            tasks.append(self._fetch_single_identifier(client, url, identifier))
                    
                    # Execute all tasks concurrently
                    if tasks:
                        fetched_items = await asyncio.gather(*tasks)
                        
                        # Process results
                        for response, identifier in fetched_items:
                            if response:
                                items = self._parse_api_response(response)
                                for item in items:
                                    id = identifier
                                    if id:
                                        self.cache[id.lower()] = item
                                        results.append(item)
                
                return results
        
        # If not using proxies or proxies not available, use original sequential logic
        for i, identifier in enumerate(to_fetch):
            try:
                # Use the existing _build_api_url method with a single-element list
                url = self._build_api_url([identifier])
                response = await self._make_api_request(url)
                
                # Parse response
                items = self._parse_api_response(response)
                
                # Update cache and results
                for item in items:
                    id = identifier
                    if id:
                        self.cache[id.lower()] = item
                        results.append(item)
            except Exception as e:
                print(f"Error fetching data for {identifier}: {e}")
            
            # Add delay between requests
            if i < len(to_fetch) - 1:
                await asyncio.sleep(delay)
        
        return results

    # Add a helper method for the parallel fetching
    async def _fetch_single_identifier(self, client, url, identifier):
        """
        Fetch data for a single identifier using the provided client.
        
        Args:
            client: httpx.AsyncClient instance
            url: API URL for this identifier
            identifier: The identifier being fetched
            
        Returns:
            Tuple of (response_json, identifier)
        """
        try:
            response = await client.get(url)
            if response.status_code == 200:
                return response.json(), identifier
        except Exception as e:
            print(f"Error fetching data for {identifier}: {e}")
        
        return None, identifier
    
    def _check_cache(self, identifiers, use_cache=True):
        """
        Check the cache for the given identifiers.
        
        Args:
            identifiers: List of identifiers to check
            use_cache: Whether to check the cache
            
        Returns:
            Tuple of (cached_results, identifiers_to_fetch)
        """
        results = []
        to_fetch = []
        
        # Check cache if requested
        if use_cache:
            for id in identifiers:
                if id.lower() in self.cache:
                    results.append(self.cache[id.lower()])
                else:
                    to_fetch.append(id)
        else:
            to_fetch = identifiers
            
        return results, list(set(to_fetch))
    
    def create_response(self, 
                      metadata: dict[str, Any] = None, 
                      errors: list[str | dict[str, str]] = None, 
                      confidence: float = 1.0) -> EnricherResponse:
        """
        Create a standardized EnricherResponse object.
        
        Args:
            metadata: The enriched metadata, or None if enrichment failed
            errors: Any errors encountered during enrichment (strings or dictionaries)
            confidence: Confidence in the enrichment (0.0-1.0)
            
        Returns:
            EnricherResponse: A standardized response object
        """
        # Initialize errors if not provided
        if errors is None:
            errors = []
        
        # Convert any string errors to the dictionary format
        formatted_errors = []
        for error in errors:
            if isinstance(error, str):
                formatted_errors.append({"GenericError": error})
            else:
                formatted_errors.append(error)
        
        return EnricherResponse(
            metadata=metadata or {},
            source=self.__class__.__name__,
            priority=self.get_priority(),
            confidence=confidence,
            errors=formatted_errors
        )
        
    def get_priority(self) -> int:
        """
        Get the priority level for this enricher.
        By default, returns the class-level PRIORITY value.
        """
        return self.PRIORITY
