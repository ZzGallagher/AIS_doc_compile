from pathlib import Path
import re
import sys

from PIL import Image
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches


DIAGRAM_FILES = [
    "power-startup-flow.png",
    "host-communication-flow.png",
    "ais-receive-flow.png",
    "navigation-input-flow.png",
    "ais-transmit-flow.png",
    "transmit-control-flow.png",
    "device-configuration-flow.png",
    "self-test-recovery-flow.png",
]


def find_sdt(document, tag_value):
    for sdt in document._element.body.findall(".//w:sdt", document._element.nsmap):
        tag = sdt.find("./w:sdtPr/w:tag", sdt.nsmap)
        if tag is not None and tag.get(qn("w:val")) == tag_value:
            return sdt
    return None


def clear_sdt_content(sdt):
    content = sdt.find("./w:sdtContent", sdt.nsmap)
    if content is None:
        content = OxmlElement("w:sdtContent")
        sdt.append(content)
    for child in list(content):
        content.remove(child)
    showing_placeholder = sdt.find("./w:sdtPr/w:showingPlcHdr", sdt.nsmap)
    if showing_placeholder is not None:
        showing_placeholder.getparent().remove(showing_placeholder)
    return content


def clean_markdown_text(text):
    return re.sub(r"`([^`]*)`", r"\1", text).strip()


def parse_markdown(markdown_path):
    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    events = []
    paragraph_lines = []
    in_mermaid = False

    def flush_paragraph():
        if paragraph_lines:
            text = clean_markdown_text(" ".join(line.strip() for line in paragraph_lines))
            if text:
                events.append(("paragraph", text))
            paragraph_lines.clear()

    for line in lines:
        stripped = line.strip()
        if stripped == "```mermaid":
            flush_paragraph()
            in_mermaid = True
            continue
        if in_mermaid:
            if stripped == "```":
                in_mermaid = False
            continue
        if not stripped:
            flush_paragraph()
            continue
        if stripped.startswith("## "):
            flush_paragraph()
            continue
        if stripped.startswith("### "):
            flush_paragraph()
            events.append(("heading3", clean_markdown_text(stripped[4:])))
            continue
        if stripped.startswith("图 "):
            flush_paragraph()
            events.append(("figure", clean_markdown_text(stripped)))
            continue
        paragraph_lines.append(stripped)
    flush_paragraph()
    return events


def move_last_body_paragraph_to(content, document):
    paragraph_element = document.paragraphs[-1]._p
    content.append(paragraph_element)
    return paragraph_element


def set_update_fields(document):
    settings = document.settings._element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def add_heading(document, content, text):
    paragraph = document.add_paragraph(style=document.styles["Heading 3"])
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run(text)
    content.append(paragraph._p)


def add_body_paragraph(document, content, text):
    paragraph = document.add_paragraph(style=document.styles["Normal"])
    paragraph.add_run(text)
    content.append(paragraph._p)


def image_size(image_path, max_width_inches, max_height_inches):
    with Image.open(image_path) as image:
        width_px, height_px = image.size
    scale = min(
        max_width_inches / width_px,
        max_height_inches / height_px,
    )
    return Inches(width_px * scale), Inches(height_px * scale)


def add_figure(document, content, image_path, caption_text, max_width, max_height):
    width, height = image_size(image_path, max_width, max_height)
    paragraph = document.add_paragraph(style=document.styles["Normal"])
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run()
    run.add_picture(str(image_path), width=width, height=height)
    drawing = paragraph._p.find(".//w:drawing", paragraph._p.nsmap)
    doc_pr = drawing.find(".//wp:docPr", drawing.nsmap) if drawing is not None else None
    if doc_pr is not None:
        doc_pr.set("descr", caption_text)
        doc_pr.set("title", caption_text)
    content.append(paragraph._p)

    caption = document.add_paragraph(style=document.styles["标题_图"])
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.keep_together = True
    caption.add_run(caption_text)
    content.append(caption._p)


def main():
    if len(sys.argv) != 5:
        raise SystemExit(
            "Usage: insert_function_design.py INPUT.docx DESIGN.md DIAGRAM_DIR OUTPUT.docx"
        )

    input_path = Path(sys.argv[1]).resolve()
    markdown_path = Path(sys.argv[2]).resolve()
    diagram_dir = Path(sys.argv[3]).resolve()
    output_path = Path(sys.argv[4]).resolve()

    document = Document(input_path)
    sdt = find_sdt(document, "function_design")
    if sdt is None:
        raise SystemExit("Content control with tag 'function_design' was not found")
    content = clear_sdt_content(sdt)

    section = document.sections[-1]
    usable_width = (section.page_width - section.left_margin - section.right_margin) / 914400
    max_width = min(usable_width * 0.9, 5.63)
    max_height = 6.8

    events = parse_markdown(markdown_path)
    figure_index = 0
    heading_count = 0
    paragraph_count = 0
    for event_type, value in events:
        if event_type == "heading3":
            add_heading(document, content, value)
            heading_count += 1
        elif event_type == "paragraph":
            add_body_paragraph(document, content, value)
            paragraph_count += 1
        elif event_type == "figure":
            if figure_index >= len(DIAGRAM_FILES):
                raise SystemExit("More figure captions than configured diagram files")
            image_path = diagram_dir / DIAGRAM_FILES[figure_index]
            if not image_path.exists():
                raise SystemExit(f"Missing diagram image: {image_path}")
            add_figure(
                document,
                content,
                image_path,
                value,
                max_width,
                max_height,
            )
            figure_index += 1

    if heading_count != 8 or paragraph_count != 16 or figure_index != 8:
        raise SystemExit(
            f"Unexpected content counts: headings={heading_count}, "
            f"paragraphs={paragraph_count}, figures={figure_index}"
        )

    set_update_fields(document)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(output_path)
    print(
        f"Inserted function design: headings={heading_count}, "
        f"paragraphs={paragraph_count}, figures={figure_index}, output={output_path}"
    )


if __name__ == "__main__":
    main()
