from abc import ABC, abstractmethod


class BaseUrlResolver(ABC):
    """
    Abstract base class for URL resolvers. Each resolver must implement:
      1. can_resolve(content, domain) -> bool
      2. resolve(content, initial_url) -> str
    """
    
    @abstractmethod
    def can_resolve(self, content: str, domain: str) -> bool:
        """
        Determines if this resolver can handle content from the given domain.
        """
        pass

    @abstractmethod
    def resolve(self, content: str, initial_url: str) -> str:
        """
        Analyzes content to extract the true content URL if embedded.
        Returns the true content URL or the initial URL if none found.
        """
        pass