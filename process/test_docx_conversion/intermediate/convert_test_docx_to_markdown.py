from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


SOURCE = Path(r"C:\Users\ZZ\Desktop\test.docx")
OUTPUT = Path(r"config\software_design.md")


def iter_blocks(parent, document: DocumentObject):
    """Yield paragraphs and tables in document order, including SDT content."""
    for child in parent.iterchildren():
        if child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                yield from iter_blocks(content, document)
        elif child.tag == qn("w:p"):
            yield Paragraph(child, document._body)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document._body)
        elif child.tag != qn("w:sectPr") and list(child):
            yield from iter_blocks(child, document)


def has_bold_text(paragraph: Paragraph) -> bool:
    return any(run.text and run.bold is True for run in paragraph.runs)


def has_12pt_text(paragraph: Paragraph) -> bool:
    runs = [run for run in paragraph.runs if run.text.strip()]
    return bool(runs) and all(run.font.size is not None and abs(run.font.size.pt - 12) < 0.01 for run in runs)


def cell_text(cell) -> str:
    # GFM table cells are single-line in the inserter grammar. The source has
    # no literal pipes; retain any unexpected line breaks as punctuation.
    return "；".join(part.strip() for part in cell.text.splitlines()).strip()


def table_to_markdown(table: Table) -> list[str]:
    rows = [[cell_text(cell) for cell in row.cells] for row in table.rows]
    if not rows:
        return []
    width = len(rows[0])
    if width == 0 or any(len(row) != width for row in rows):
        raise ValueError("source table has inconsistent column counts")
    if any("|" in cell for row in rows for cell in row):
        raise ValueError("source table contains a literal pipe unsupported by the parser")

    lines = [
        "| " + " | ".join(f"**{cell}**" for cell in rows[0]) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return lines


def paragraph_to_markdown(paragraph: Paragraph, next_block) -> str | None:
    text = paragraph.text.strip()
    if not text:
        return None

    if paragraph is first_paragraph:
        return f"# {text}"
    if has_bold_text(paragraph):
        return f"## {text}"
    if isinstance(next_block, Table) and has_12pt_text(paragraph):
        return f"[[{text}]]"
    if has_12pt_text(paragraph) and isinstance(next_block, Paragraph) and len(next_block.text.strip()) > 80:
        return f"### {text}"
    return text


def convert() -> Path:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    document = Document(SOURCE)
    blocks = list(iter_blocks(document.element.body, document))

    global first_paragraph
    first_paragraph = next(
        block for block in blocks if isinstance(block, Paragraph) and block.text.strip()
    )

    rendered: list[str] = []
    for index, block in enumerate(blocks):
        next_block = blocks[index + 1] if index + 1 < len(blocks) else None
        if isinstance(block, Paragraph):
            value = paragraph_to_markdown(block, next_block)
            if value:
                rendered.append(value)
        else:
            table = table_to_markdown(block)
            if table:
                rendered.append("\n".join(table))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n\n".join(rendered) + "\n", encoding="utf-8")
    return OUTPUT


if __name__ == "__main__":
    print(convert())
