from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from tools.word_template_inserter.profiles.generic import fill_generic


def append_text(element, text: str) -> None:
    run = OxmlElement("w:r")
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    element.append(run)


def set_style_numbering(document: Document, level: int, num_id: int) -> None:
    style = document.styles[f"Heading {level}"].element
    properties = style.find(qn("w:pPr"))
    if properties is None:
        properties = OxmlElement("w:pPr")
        style.append(properties)
    existing = properties.find(qn("w:numPr"))
    if existing is not None:
        properties.remove(existing)
    num_pr = OxmlElement("w:numPr")
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), str(level - 1))
    number_id = OxmlElement("w:numId")
    number_id.set(qn("w:val"), str(num_id))
    num_pr.append(ilvl)
    num_pr.append(number_id)
    properties.append(num_pr)


def add_level(
    abstract,
    *,
    level: int,
    style_id: str,
    never_restart: bool = False,
) -> None:
    item = OxmlElement("w:lvl")
    item.set(qn("w:ilvl"), str(level))
    start = OxmlElement("w:start")
    start.set(qn("w:val"), "1")
    item.append(start)
    number_format = OxmlElement("w:numFmt")
    number_format.set(qn("w:val"), "decimal")
    item.append(number_format)
    paragraph_style = OxmlElement("w:pStyle")
    paragraph_style.set(qn("w:val"), style_id)
    item.append(paragraph_style)
    level_text = OxmlElement("w:lvlText")
    level_text.set(
        qn("w:val"),
        ".".join(f"%{index}" for index in range(1, level + 2))
        + "\u3000",
    )
    item.append(level_text)
    alignment = OxmlElement("w:lvlJc")
    alignment.set(qn("w:val"), "left")
    item.append(alignment)
    paragraph_properties = OxmlElement("w:pPr")
    indentation = OxmlElement("w:ind")
    indentation.set(qn("w:left"), str(level * 360))
    indentation.set(qn("w:hanging"), "360")
    paragraph_properties.append(indentation)
    item.append(paragraph_properties)
    if never_restart:
        restart = OxmlElement("w:lvlRestart")
        restart.set(qn("w:val"), "0")
        item.append(restart)
    abstract.append(item)


def configure_numbering(document: Document) -> None:
    numbering = document.part.numbering_part.element
    for child in list(numbering):
        numbering.remove(child)

    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), "1")
    nsid = OxmlElement("w:nsid")
    nsid.set(qn("w:val"), "13572468")
    abstract.append(nsid)
    multi_level = OxmlElement("w:multiLevelType")
    multi_level.set(qn("w:val"), "multilevel")
    abstract.append(multi_level)
    template_id = OxmlElement("w:tmpl")
    template_id.set(qn("w:val"), "24681357")
    abstract.append(template_id)
    for level in range(5):
        add_level(
            abstract,
            level=level,
            style_id=document.styles[f"Heading {level + 1}"].style_id,
            never_restart=level == 2,
        )
    numbering.append(abstract)

    num = OxmlElement("w:num")
    num.set(qn("w:numId"), "1")
    abstract_reference = OxmlElement("w:abstractNumId")
    abstract_reference.set(qn("w:val"), "1")
    num.append(abstract_reference)
    level_override = OxmlElement("w:lvlOverride")
    level_override.set(qn("w:ilvl"), "0")
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "4")
    level_override.append(start_override)
    num.append(level_override)
    numbering.append(num)

    for level in range(1, 6):
        set_style_numbering(document, level, 1)


def append_content_control(document: Document, tag_value: str) -> None:
    content_control = OxmlElement("w:sdt")
    properties = OxmlElement("w:sdtPr")
    tag = OxmlElement("w:tag")
    tag.set(qn("w:val"), tag_value)
    properties.append(tag)
    content = OxmlElement("w:sdtContent")
    placeholder = OxmlElement("w:p")
    append_text(placeholder, "此处由 generic profile 填充")
    content.append(placeholder)
    content_control.append(properties)
    content_control.append(content)
    document._element.body.append(content_control)


def configure_layout(document: Document) -> None:
    section = document.sections[0]
    section.start_type = WD_SECTION.NEW_PAGE
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.6)
    section.bottom_margin = Cm(1.6)
    section.left_margin = Cm(1.8)
    section.right_margin = Cm(1.8)

    normal = document.styles["Normal"]
    normal.font.name = "SimSun"
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(3)
    for level, size in ((1, 15), (2, 13), (3, 11), (4, 10.5), (5, 10.5)):
        style = document.styles[f"Heading {level}"]
        style.font.name = "SimHei"
        style.font.size = Pt(size)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(5)
        style.paragraph_format.space_after = Pt(2)
        style.paragraph_format.keep_with_next = True


def build_source(path: Path, tag_value: str) -> None:
    document = Document()
    configure_layout(document)
    configure_numbering(document)
    document.add_paragraph("技术方案", style="Heading 1")
    for index in range(1, 4):
        document.add_paragraph(
            f"前置二级标题 {index}",
            style="Heading 2",
        )
    for index in range(1, 9):
        document.add_paragraph(
            f"前置三级标题 {index}",
            style="Heading 3",
        )
    document.add_paragraph("自动编号回归测试", style="Heading 2")
    append_content_control(document, tag_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_docx", type=Path)
    parser.add_argument("markdown", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", default="automatic_numbering_test")
    args = parser.parse_args()
    if args.source_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("输入和输出 DOCX 路径必须不同")
    if args.source_docx.exists() or args.output_docx.exists():
        raise FileExistsError("拒绝覆盖已有回归测试文档")

    build_source(args.source_docx, args.tag)
    fill_generic(
        args.source_docx,
        args.markdown,
        args.output_docx,
        target_tag=args.tag,
        normal_style="Normal",
        figure_caption_style="Normal",
        table_caption_style="Normal",
        table_style="Table Grid",
        table_cell_style="Normal",
    )
    print(args.output_docx)


if __name__ == "__main__":
    main()
