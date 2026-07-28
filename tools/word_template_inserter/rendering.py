from __future__ import annotations

import re

from docx.document import Document as DocumentObject
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph


def add_plain_text(paragraph: Paragraph, text: str) -> None:
    paragraph.add_run(text)


def add_inline_code_text(paragraph: Paragraph, text: str) -> None:
    """Add text while retaining the requirements profile's inline-code emphasis."""
    text = text.replace(r"\-", "-").strip()
    for part in re.split(r"(`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Courier New"
            run._element.get_or_add_rPr().get_or_add_rFonts().set(
                qn("w:eastAsia"), "Courier New"
            )
        else:
            paragraph.add_run(part)


def usable_document_width(document: DocumentObject) -> int:
    widths = [
        int(section.page_width - section.left_margin - section.right_margin)
        for section in document.sections
    ]
    if not widths:
        raise ValueError("Word 文档没有可用节信息")
    return min(widths)


def set_inline_shape_alt_text(inline_shape, description: str, name: str) -> None:
    properties = inline_shape._inline.docPr
    properties.set("name", name)
    if description:
        properties.set("descr", description)
