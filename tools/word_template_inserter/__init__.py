"""Insert structured Markdown content into tagged Word template controls."""

from .profiles.generic import fill_generic
from .profiles.requirements import fill_requirements

__all__ = ["fill_generic", "fill_requirements"]
__version__ = "0.1.0"
