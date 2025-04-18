"""
Models Module - Data structures for the GTRex Scraper

This module defines the data structures used throughout the GTRex Scraper.
It includes Pydantic models for validation, serialization, and deserialization
of metadata.

Key Components:
- MetadataItem: Main data model representing scholarly article metadata
- Creator: Data model for article authors and contributors
"""

from .metadata import MetadataItem, Creator

__all__ = [
    "MetadataItem",
    "Creator"
]
