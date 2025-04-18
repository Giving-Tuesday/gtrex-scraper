"""
Adapters Module - Legacy system integration for the GTRex Scraper

This module provides adapters that allow the new GTRex Scraper architecture
to interface with legacy code and systems. It ensures backward compatibility
while enabling the use of the new, more modular components.

Key Components:
- LegacyAdapter: Adapts the new metadata service to work with legacy code
"""

from .legacy_adapter import LegacyAdapter

__all__ = [
    "LegacyAdapter"
]
