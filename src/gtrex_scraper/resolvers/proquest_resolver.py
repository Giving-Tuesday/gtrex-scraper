import re

from ..utils.logging_setup import setup_logger
from .base_resolver import BaseUrlResolver

logger = setup_logger(name=__name__)

class ProQuestResolver(BaseUrlResolver):
    """
    Resolver for ProQuest websites that embeds the true content URL in the initial response.
    """
    DOCUMENT_ID_PAT = re.compile(r"-MSTAR_(\d*)")
    
    def can_resolve(self, content: str, domain: str) -> bool:
        """
        Check if this is a ProQuest domain and has content we can resolve.
        """
        proquest_domains = [
            "search.proquest.com", 
            "proquest.com",
            "www.proquest.com"
        ]
        return any(d in domain for d in proquest_domains)

    def resolve(self, content, initial_url):
        """
        Extract the true content URL using your pattern.
        No HTTP requests here - just pattern extraction.
        """
        try:
            # Search for the pattern in the content
            match = self.DOCUMENT_ID_PAT.search(content)
            if match:
                document_id = match.group(1)
                true_url = f"https://proquest.com/docview/{document_id}/abstract/?fromunauthdoc=true"
                logger.info(f"Resolved ProQuest URL: {initial_url} → {true_url}")
                return true_url
            
            # Pattern not found, return original URL
            return initial_url
        except Exception as e:
            logger.error(f"Error resolving ProQuest URL: {str(e)}")
            return initial_url