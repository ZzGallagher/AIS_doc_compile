from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def direct_body_items(document: Document):
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)
        elif child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is None:
                continue
            for nested in content:
                if nested.tag == qn("w:p"):
                    yield Paragraph(nested, document)
                elif nested.tag == qn("w:tbl"):
                    yield Table(nested, document)


def text_of(paragraph: Paragraph) -> str:
    return "".join(run.text for run in paragraph.runs).replace("\u00a0", " ").strip()


def image_refs(paragraph: Paragraph) -> list[dict[str, str]]:
    refs = []
    for drawing in paragraph._p.iter(qn("w:drawing")):
        blip = drawing.find(".//a:blip", NS)
        if blip is None:
            continue
        rel_id = blip.get(qn("r:embed"))
        if not rel_id:
            continue
        part = paragraph.part.related_parts.get(rel_id)
        refs.append({"rel_id": rel_id, "partname": str(part.partname) if part else ""})
    return refs


def table_rows(table: Table) -> list[list[str]]:
    return [[cell.text.replace("\n", " / ").replace("\u00a0", " ").strip() for cell in row.cells] for row in table.rows]


def paragraph_outline_level(paragraph: Paragraph) -> int | None:
    element = paragraph._p.find(qn("w:pPr") + "/" + qn("w:outlineLvl"))
    if element is None:
        return None
    value = element.get(qn("w:val"))
    return int(value) if value is not None and value.isdigit() else None


def drawing_descriptions(paragraph: Paragraph) -> list[str]:
    descriptions = []
    for drawing in paragraph._p.iter(qn("w:drawing")):
        doc_pr = drawing.find(".//" + qn("wp:docPr"))
        if doc_pr is not None:
            descriptions.append((doc_pr.get("descr") or doc_pr.get("name") or "").strip())
    return descriptions


def source_content_items(document: Document):
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                for nested in content:
                    if nested.tag == qn("w:p"):
                        yield Paragraph(nested, document)
                    elif nested.tag == qn("w:tbl"):
                        yield Table(nested, document)
        elif child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def clean_heading(text: str) -> str:
    return re.sub(r"^\s*\d+(?:\.\d+)+[\s\u3000]+", "", text).strip()


def clean_caption(text: str, kind: str) -> str:
    label = "图" if kind == "figure" else "表"
    return re.sub(rf"^\s*(?:{label}|{kind})\s*\d+(?:[-.\u2014]\d+)?\s*[:：]?\s*", "", text, flags=re.I).strip()


def escape_table_cell(text: str) -> str:
    return text.replace("|", "／").replace("\n", " / ").strip()


def extract_media(source: Path, material_dir: Path) -> dict[str, str]:
    material_dir.mkdir(parents=True, exist_ok=True)
    mapping = {}
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            if not name.startswith("word/media/") or name.endswith("/"):
                continue
            destination = material_dir / Path(name).name
            if destination.exists():
                raise FileExistsError(f"图片目标已存在，拒绝覆盖：{destination}")
            destination.write_bytes(archive.read(name))
            mapping["/" + name] = destination.name
    return mapping


def markdown_from_docx(source: Path, markdown_output: Path, material_dir: Path) -> dict[str, int]:
    document = Document(source)
    media_mapping = extract_media(source, material_dir)
    lines: list[str] = []
    counts = Counter()
    items = list(source_content_items(document))
    index = 0
    while index < len(items):
        item = items[index]
        if isinstance(item, Table):
            rows = table_rows(item)
            if not rows:
                index += 1
                continue
            header = [f"**{escape_table_cell(value) or '未命名列'}**" for value in rows[0]]
            lines.extend(["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"])
            for row in rows[1:]:
                normalized = (row + [""] * len(header))[: len(header)]
                lines.append("| " + " | ".join(escape_table_cell(value) for value in normalized) + " |")
            lines.append("")
            counts["tables"] += 1
            index += 1
            continue

        text = text_of(item)
        images = image_refs(item)
        if images:
            for image_index, image in enumerate(images):
                filename = media_mapping.get(image["partname"])
                if not filename:
                    raise RuntimeError(f"图片关系未找到对应媒体文件：{image['partname']}")
                descriptions = drawing_descriptions(item)
                alt = descriptions[image_index] if image_index < len(descriptions) else ""
                alt = alt or Path(filename).stem
                lines.append(f"![{alt}](material/{filename})")
                lines.append("")
                counts["images"] += 1
            if text:
                lines.append(text)
                lines.append("")
            if index + 1 < len(items) and isinstance(items[index + 1], Paragraph):
                following = items[index + 1]
                following_text = text_of(following)
                if following_text and not image_refs(following) and paragraph_outline_level(following) is None:
                    lines[-1:-1] = [f"(({clean_caption(following_text, 'figure')}))", ""]
                    counts["figure_captions"] += 1
                    index += 1
            index += 1
            continue

        outline = paragraph_outline_level(item)
        if outline is not None and 0 <= outline <= 4:
            lines.append("#" * (outline + 1) + " " + clean_heading(text))
            lines.append("")
            counts["headings"] += 1
        elif text:
            if index + 1 < len(items) and isinstance(items[index + 1], Table):
                lines.append(f"[[{clean_caption(text, 'table')}]]")
                counts["table_captions"] += 1
            else:
                lines.append(text)
                counts["paragraphs"] += 1
            lines.append("")
        index += 1
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return dict(counts)


def main(source: Path, output: Path) -> None:
    document = Document(source)
    styles = Counter()
    items = []
    image_counts = Counter()
    for index, item in enumerate(direct_body_items(document), 1):
        if isinstance(item, Paragraph):
            text = text_of(item)
            style = item.style.name if item.style else ""
            styles[style] += 1
            images = image_refs(item)
            for image in images:
                image_counts[image["partname"]] += 1
            if text or images:
                items.append({"index": index, "type": "paragraph", "style": style, "outline_level": paragraph_outline_level(item), "text": text, "images": images})
        else:
            items.append({"index": index, "type": "table", "style": item.style.name if item.style else "", "rows": table_rows(item)})
    with zipfile.ZipFile(source) as archive:
        media = sorted(name for name in archive.namelist() if name.startswith("word/media/"))
    payload = {"source": str(source), "paragraph_styles": styles, "media": media, "image_usage": image_counts, "items": items}
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        main(Path(sys.argv[1]), Path(sys.argv[2]))
    elif len(sys.argv) == 5 and sys.argv[1] == "convert":
        summary = markdown_from_docx(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
        print(json.dumps(summary, ensure_ascii=False))
    else:
        raise SystemExit("usage: inventory_docx.py SOURCE.docx OUTPUT.json | convert SOURCE.docx OUTPUT.md MATERIAL_DIR")
