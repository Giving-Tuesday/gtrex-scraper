"""
Domain-Specific Extractors Module - Publisher-specific metadata extractors

This module contains specialized extractors for specific academic publishers,
platforms, and repositories. Each extractor is tailored to the unique structure
and metadata format of a particular scholarly content provider.

These extractors have the highest priority in the extraction pipeline as they
are specifically designed for their target domains and can extract the most
accurate and complete metadata.
"""

from .aomjournals_extractor import AOMJournalsExtractor
from .bristoluniversitypress_extractor import BristolUniversityPressExtractor
from .degruyter_extractor import DeGruyterExtractor
from .ebscohost_extractor import EbscoHostExtractor
from .emerald_extractor import EmeraldExtractor
from .frontiers_extractor import FrontiersExtractor
from .guilfordjournals_extractor import GuilfordJournalsExtractor
from .healthaffairs_extractor import HealthAffairsExtractor
from .informit_extractor import InformitExtractor
from .mdpi_extractor import MDPIExtractor
from .oup_extractor import OUPExtractor
from .plos_extractor import PlosExtractor
from .proquest_extractor import ProQuestExtractor
from .researchgate_extractor import ResearchGateExtractor
from .sage_extractor import SageExtractor
from .sciencedirect_extractor import ScienceDirectExtractor
from .springer_extractor import SpringerExtractor
from .tandfonline_extractor import TandfonlineExtractor
from .taylorfrancis_extractor import TaylorFrancisExtractor
from .uchicagojournals_extractor import UChicagoJournalsExtractor
from .wiley_extractor import WileyExtractor

__all__ = [
    "TandfonlineExtractor",
    "SpringerExtractor",
    "WileyExtractor",
    "FrontiersExtractor",
    "PlosExtractor",
    "SageExtractor",
    "ResearchGateExtractor",
    "OUPExtractor",
    "MDPIExtractor",
    "EmeraldExtractor",
    "ScienceDirectExtractor",
    "TaylorFrancisExtractor",
    "GuilfordJournalsExtractor",
    "UChicagoJournalsExtractor",
    "HealthAffairsExtractor",
    "DeGruyterExtractor",
    "AOMJournalsExtractor",
    "BristolUniversityPressExtractor",
    "ProQuestExtractor",
    "InformitExtractor",
    "EbscoHostExtractor"
]
