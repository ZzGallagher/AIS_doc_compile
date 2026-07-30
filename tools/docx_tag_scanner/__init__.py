"""Recursively locate Word content-control Tags in DOCX files."""

from .scanner import (
    MultiScanResult,
    ScanResult,
    scan_directory,
    scan_directory_tags,
    scan_docx,
    scan_docx_tags,
)

__all__ = [
    "MultiScanResult",
    "ScanResult",
    "scan_directory",
    "scan_directory_tags",
    "scan_docx",
    "scan_docx_tags",
]
