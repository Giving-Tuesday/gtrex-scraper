from typing import List

from .base_resolver import BaseUrlResolver
from .proquest_resolver import ProQuestResolver


class ResolverFactory:
    """
    Factory that creates and manages URL resolvers.
    """
    
    def __init__(self):
        """
        Initialize with a list of available resolvers.
        """
        self.resolvers: List[BaseUrlResolver] = [
            ProQuestResolver(),
        ]
    
    def get_resolver(self, content: str, domain: str) -> BaseUrlResolver:
        """
        Find the appropriate resolver for the given content and domain.
        
        Args:
            content: The fetched content as a string
            domain: The domain of the URL
            
        Returns:
            BaseUrlResolver: The appropriate resolver, or None if none found
        """
        for resolver in self.resolvers:
            if resolver.can_resolve(content, domain):
                return resolver
        return None