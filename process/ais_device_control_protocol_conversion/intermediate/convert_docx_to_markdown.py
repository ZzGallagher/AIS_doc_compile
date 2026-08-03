from __future__ import annotations

from pathlib import Path

from docx.document import Document as DocumentObject
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from docx import Document


DESKTOP = Path(r"C:\Users\ZZ\Desktop")
OUTPUT = Path(r"process\ais_device_control_protocol_conversion\markdown\ais_device_control_protocol_0615.md")


def find_source() -> Path:
    matches = sorted(DESKTOP.glob("*0615(1).docx"))
    if len(matches) != 1:
        raise RuntimeError(f"expected exactly one source DOCX, found {len(matches)}")
    return matches[0]


def cell_text(cell: _Cell) -> str:
    # The source tables contain single-line cells. Preserve any unexpected
    # internal line breaks as readable Chinese punctuation for GFM cells.
    return "；".join(part.strip() for part in cell.text.splitlines()).strip()


def table_to_markdown(table: Table) -> list[str]:
    rows = [[cell_text(cell) for cell in row.cells] for row in table.rows]
    if not rows:
        return []
    width = len(rows[0])
    if width == 0 or any(len(row) != width for row in rows):
        raise ValueError("source table has inconsistent column counts")

    def render_cell(value: str, header: bool = False) -> str:
        # The source contains no literal pipe characters in table cells. Keep
        # the check here so an accidental future source change fails loudly.
        if "|" in value:
            raise ValueError(f"literal pipe in table cell: {value}")
        return f"**{value}**" if header and value else value

    lines = [
        "| " + " | ".join(render_cell(value, header=True) for value in rows[0]) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    lines.extend(
        "| " + " | ".join(render_cell(value) for value in row) + " |"
        for row in rows[1:]
    )
    return lines


def iter_body_blocks(document: DocumentObject):
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document._body)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document._body)


def paragraph_to_markdown(paragraph: Paragraph) -> str | None:
    text = paragraph.text.strip()
    if not text:
        return None

    style_name = paragraph.style.name if paragraph.style is not None else ""
    if style_name == "Title":
        return f"# {text}"
    if style_name.startswith("Heading "):
        try:
            original_level = int(style_name.split()[-1])
        except ValueError:
            original_level = 1
        # Keep the document title as the only H1. The original Word Heading 1
        # sections therefore become controlled Markdown H2 sections.
        markdown_level = min(max(original_level + 1, 2), 5)
        return f"{'#' * markdown_level} {text}"
    return text


def convert() -> Path:
    source = find_source()
    document = Document(source)
    blocks: list[str] = []
    for block in iter_body_blocks(document):
        if isinstance(block, Paragraph):
            rendered = paragraph_to_markdown(block)
            if rendered:
                blocks.append(rendered)
        else:
            rendered_table = table_to_markdown(block)
            if rendered_table:
                blocks.append("\n".join(rendered_table))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return OUTPUT


if __name__ == "__main__":
    print(convert())
