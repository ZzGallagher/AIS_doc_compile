"""Fill tagged Word template controls from Word or controlled Markdown."""

from .profiles.generic import fill_generic
from .word import fill_word

__all__ = ["fill_generic", "fill_word"]
__version__ = "0.2.0"
