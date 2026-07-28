from __future__ import annotations

import importlib.util
import re
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Twips
from docx.text.paragraph import Paragraph

from ..controls import (
    find_content_control_by_tag,
    replace_content_control_contents,
)
from ..markdown import clean_markdown_text
from ..models import Block, FillSummary
from ..package_io import save_targeted_package
from ..rendering import add_inline_code_text


def load_table_geometry(skill_root: Path):
    module_path = skill_root / "scripts" / "table_geometry.py"
    spec = importlib.util.spec_from_file_location("table_geometry", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载表格几何工具：{module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_requirements_section(markdown_path: Path) -> tuple[list[Block], list[str]]:
    """Parse the section from '# 3. 技术要求' to the next '# 4.' heading."""
    lines = markdown_path.read_text(encoding="utf-8-sig").splitlines()
    try:
        start = next(
            index
            for index, line in enumerate(lines)
            if re.match(r"^#\s+3\.\s*技术要求\s*$", line)
        )
        end = next(
            index
            for index, line in enumerate(lines[start + 1 :], start + 1)
            if re.match(r"^#\s+4\.\s*", line)
        )
    except StopIteration as exc:
        raise ValueError(
            "未找到完整的“# 3. 技术要求”至“# 4.”Markdown 章节范围"
        ) from exc

    section = lines[start + 1 : end]
    blocks: list[Block] = []
    expected: list[str] = []
    index = 0
    while index < len(section):
        line = section[index].strip()
        if not line:
            index += 1
            continue

        heading = re.match(r"^(#{2,6})\s+(.+?)\s*$", line)
        if heading:
            raw_title = clean_markdown_text(heading.group(2))
            numbered_title = re.match(r"^(\d+(?:\.\d+)*)\s+(.+)$", raw_title)
            source_number = numbered_title.group(1) if numbered_title else None
            title = numbered_title.group(2) if numbered_title else raw_title
            blocks.append(
                {
                    "type": "heading",
                    "level": len(heading.group(1)),
                    "text": title,
                    "source_number": source_number,
                }
            )
            expected.append(title)
            index += 1
            continue

        if line.startswith("|"):
            table_lines = []
            while index < len(section) and section[index].strip().startswith("|"):
                table_lines.append(section[index].strip())
                index += 1
            rows = []
            for table_line in table_lines:
                cells = [
                    clean_markdown_text(cell)
                    for cell in table_line.strip("|").split("|")
                ]
                if all(
                    re.fullmatch(r":?-{3,}:?", cell.replace(" ", ""))
                    for cell in cells
                ):
                    continue
                rows.append(cells)
                expected.extend(cells)
            if not rows:
                raise ValueError("技术要求章节中存在没有数据行的 Markdown 表格")
            if any(len(row) != len(rows[0]) for row in rows):
                raise ValueError("技术要求章节中的 Markdown 表格列数不一致")
            blocks.append({"type": "table", "rows": rows})
            continue

        numbered = re.match(r"^\d+\.\s+(.+)$", line)
        if numbered:
            items = []
            while index < len(section):
                item_match = re.match(r"^\d+\.\s+(.+)$", section[index].strip())
                if not item_match:
                    break
                text = clean_markdown_text(item_match.group(1))
                items.append(text)
                expected.append(text)
                index += 1
            blocks.append({"type": "numbered_list", "items": items})
            continue

        bullet = re.match(r"^-\s+(.+)$", line)
        if bullet:
            items = []
            while index < len(section):
                item_match = re.match(r"^-\s+(.+)$", section[index].strip())
                if not item_match:
                    break
                text = clean_markdown_text(item_match.group(1))
                items.append(text)
                expected.append(text)
                index += 1
            blocks.append({"type": "bullet_list", "items": items})
            continue

        paragraph_lines = [line]
        index += 1
        while index < len(section) and section[index].strip():
            candidate = section[index].strip()
            if (
                re.match(r"^#{2,6}\s+", candidate)
                or candidate.startswith("|")
                or re.match(r"^\d+\.\s+", candidate)
                or re.match(r"^-\s+", candidate)
            ):
                break
            paragraph_lines.append(candidate)
            index += 1
        text = clean_markdown_text(" ".join(paragraph_lines))
        blocks.append({"type": "paragraph", "text": text})
        expected.append(text)
    return blocks, expected


def _next_id(elements, attr_name: str) -> int:
    values = [
        int(element.get(qn(attr_name)))
        for element in elements
        if element.get(qn(attr_name)) is not None
    ]
    return max(values, default=0) + 1


def _add_numbering_instance(numbering, abstract_num_id: int) -> int:
    num_id = _next_id(numbering.findall(qn("w:num")), "w:numId")
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_num_id))
    num.append(abstract_ref)
    level_override = OxmlElement("w:lvlOverride")
    level_override.set(qn("w:ilvl"), "0")
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "1")
    level_override.append(start_override)
    num.append(level_override)
    numbering.append(num)
    return num_id


def _add_plain_numbering_instance(
    numbering,
    abstract_num_id: int,
    *,
    restart_level: int | None = None,
) -> int:
    num_id = _next_id(numbering.findall(qn("w:num")), "w:numId")
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_num_id))
    num.append(abstract_ref)
    if restart_level is not None:
        level_override = OxmlElement("w:lvlOverride")
        level_override.set(qn("w:ilvl"), str(restart_level))
        start_override = OxmlElement("w:startOverride")
        start_override.set(qn("w:val"), "1")
        level_override.append(start_override)
        num.append(level_override)
    numbering.append(num)
    return num_id


def _add_heading_group_numbering(
    numbering,
    parent_number: str,
    heading_style_id: str,
) -> int:
    """Clone the template's Heading 3 numbering instead of assuming a fixed ID."""
    template = None
    for abstract in numbering.findall(qn("w:abstractNum")):
        for level in abstract.findall(qn("w:lvl")):
            if level.get(qn("w:ilvl")) != "2":
                continue
            paragraph_style = level.find(qn("w:pStyle"))
            if (
                paragraph_style is not None
                and paragraph_style.get(qn("w:val")) == heading_style_id
            ):
                template = abstract
                break
        if template is not None:
            break
    if template is None:
        raise RuntimeError(
            "未找到与 Heading 3 样式关联的三级标题编号定义。"
        )

    abstract = deepcopy(template)
    abstract_id = _next_id(
        numbering.findall(qn("w:abstractNum")),
        "w:abstractNumId",
    )
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    nsid = abstract.find(qn("w:nsid"))
    if nsid is not None:
        nsid.set(qn("w:val"), f"A15{abstract_id:05X}")
    template_id = abstract.find(qn("w:tmpl"))
    if template_id is not None:
        template_id.set(qn("w:val"), f"A16{abstract_id:05X}")
    for level in abstract.findall(qn("w:lvl")):
        if level.get(qn("w:ilvl")) != "2":
            continue
        start = level.find(qn("w:start"))
        if start is not None:
            start.set(qn("w:val"), "1")
        level_text = level.find(qn("w:lvlText"))
        if level_text is not None:
            level_text.set(qn("w:val"), f"{parent_number}.%3")
        restart = level.find(qn("w:lvlRestart"))
        if restart is not None:
            level.remove(restart)

    first_num_index = next(
        (
            index
            for index, child in enumerate(numbering)
            if child.tag == qn("w:num")
        ),
        len(numbering),
    )
    numbering.insert(first_num_index, abstract)
    return _add_plain_numbering_instance(
        numbering,
        abstract_id,
        restart_level=2,
    )


def _add_bullet_abstract(numbering) -> int:
    abstract_id = _next_id(
        numbering.findall(qn("w:abstractNum")),
        "w:abstractNumId",
    )
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    multi = OxmlElement("w:multiLevelType")
    multi.set(qn("w:val"), "singleLevel")
    abstract.append(multi)

    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    for tag, value in (
        ("w:start", "1"),
        ("w:numFmt", "bullet"),
        ("w:lvlText", "•"),
        ("w:lvlJc", "left"),
    ):
        element = OxmlElement(tag)
        element.set(qn("w:val"), value)
        level.append(element)
    paragraph_properties = OxmlElement("w:pPr")
    indent = OxmlElement("w:ind")
    indent.set(qn("w:left"), "720")
    indent.set(qn("w:hanging"), "360")
    paragraph_properties.append(indent)
    level.append(paragraph_properties)
    run_properties = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        fonts.set(qn(attribute), "Arial")
    run_properties.append(fonts)
    level.append(run_properties)
    abstract.append(level)
    numbering.insert(0, abstract)
    return abstract_id


def _set_paragraph_numbering(paragraph, num_id: int) -> None:
    paragraph_properties = paragraph._p.get_or_add_pPr()
    numbering_properties = paragraph_properties.find(qn("w:numPr"))
    if numbering_properties is None:
        numbering_properties = OxmlElement("w:numPr")
        paragraph_properties.append(numbering_properties)
    level = OxmlElement("w:ilvl")
    level.set(qn("w:val"), "0")
    number_id = OxmlElement("w:numId")
    number_id.set(qn("w:val"), str(num_id))
    numbering_properties.append(level)
    numbering_properties.append(number_id)
    paragraph.paragraph_format.left_indent = Twips(720)
    paragraph.paragraph_format.first_line_indent = Twips(-360)


def _add_repeat_table_header(row) -> None:
    properties = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    properties.append(header)


def _shade_cell(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def _clear_run_font_overrides(run) -> None:
    properties = run._element.rPr
    if properties is None:
        return
    for tag in ("w:rFonts", "w:sz", "w:szCs"):
        element = properties.find(qn(tag))
        if element is not None:
            properties.remove(element)


def _choose_table_weights(rows: list[list[str]]) -> list[float]:
    columns = len(rows[0])
    return {
        2: [0.28, 0.72],
        3: [0.16, 0.16, 0.68],
        4: [0.18, 0.31, 0.18, 0.33],
        6: [0.12, 0.20, 0.29, 0.16, 0.11, 0.12],
    }.get(columns, [1.0] * columns)


def _format_table(table, geometry, usable_width: int) -> None:
    rows = table.rows
    columns = len(rows[0].cells)
    weights = _choose_table_weights(
        [[cell.text for cell in row.cells] for row in rows]
    )
    widths = geometry.column_widths_from_weights(weights, usable_width)
    geometry.apply_table_geometry(
        table,
        widths,
        table_width_dxa=usable_width,
        indent_dxa=None,
        cell_margins_dxa={"top": 90, "bottom": 90, "start": 100, "end": 100},
    )
    table.style = "Table Grid"
    _add_repeat_table_header(rows[0])

    centered_columns = {
        2: {0},
        3: {0, 1},
        4: {0, 2},
        6: {0, 1, 4, 5},
    }.get(columns, set())
    for row_index, row in enumerate(rows):
        for column_index, cell in enumerate(row.cells):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index == 0:
                _shade_cell(cell, "D9E2F3")
            for paragraph in cell.paragraphs:
                paragraph.style = "表格文字"
                paragraph.paragraph_format.first_line_indent = None
                paragraph.paragraph_format.left_indent = None
                paragraph.paragraph_format.space_before = None
                paragraph.paragraph_format.space_after = None
                paragraph.paragraph_format.line_spacing = None
                paragraph.alignment = (
                    WD_ALIGN_PARAGRAPH.CENTER
                    if row_index == 0 or column_index in centered_columns
                    else WD_ALIGN_PARAGRAPH.LEFT
                )
                for run in paragraph.runs:
                    _clear_run_font_overrides(run)
                    run.bold = row_index == 0


def _set_update_fields(document: Document, enabled: bool = True) -> None:
    settings = document.settings._element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true" if enabled else "false")


def _find_requirement_placeholder(document: Document):
    body = document._element.body
    found_heading = False
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            text = "".join(
                element.text or "" for element in child.iter(qn("w:t"))
            )
            style = child.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            style_id = style.get(qn("w:val")) if style is not None else ""
            if (
                text.strip() == "需求分析"
                and style_id == document.styles["Heading 1"].style_id
            ):
                found_heading = True
                continue
        if found_heading and child.tag == qn("w:sdt"):
            placeholder_text = "".join(
                element.text or "" for element in child.iter(qn("w:t"))
            ).strip()
            if "单击此处输入文字" in placeholder_text:
                return child
    raise RuntimeError("未找到“需求分析”后的正文占位控件。")


def make_blocks(document: Document, blocks: list[Block], geometry) -> list:
    created = []
    numbering = document.part.numbering_part.element
    bullet_abstract_id = _add_bullet_abstract(numbering)
    decimal_abstract_id = 2
    heading_group_num_ids: dict[str, int] = {}
    heading_3_style_id = document.styles["Heading 3"].style_id
    usable_width = geometry.section_content_width_dxa(document.sections[-1])

    for block in blocks:
        block_type = block["type"]
        if block_type == "heading":
            level = min(block["level"], 4)
            paragraph = document.add_paragraph(style=f"Heading {level}")
            if level == 3 and block.get("source_number"):
                parent_number = block["source_number"].rsplit(".", 1)[0]
                num_id = heading_group_num_ids.get(parent_number)
                if num_id is None:
                    num_id = _add_heading_group_numbering(
                        numbering,
                        parent_number,
                        heading_3_style_id,
                    )
                    heading_group_num_ids[parent_number] = num_id
                _set_paragraph_numbering(paragraph, num_id)
                num_pr = paragraph._p.get_or_add_pPr().find(qn("w:numPr"))
                if num_pr is not None:
                    ilvl = num_pr.find(qn("w:ilvl"))
                    if ilvl is not None:
                        ilvl.set(qn("w:val"), "2")
                paragraph.paragraph_format.left_indent = None
                paragraph.paragraph_format.first_line_indent = None
                paragraph.add_run(" ")
            add_inline_code_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type == "paragraph":
            paragraph = document.add_paragraph(style="Normal")
            add_inline_code_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type in {"numbered_list", "bullet_list"}:
            abstract_id = (
                decimal_abstract_id
                if block_type == "numbered_list"
                else bullet_abstract_id
            )
            num_id = _add_numbering_instance(numbering, abstract_id)
            for item in block["items"]:
                paragraph = document.add_paragraph(style="Normal")
                _set_paragraph_numbering(paragraph, num_id)
                add_inline_code_text(paragraph, item)
                created.append(paragraph._element)
        elif block_type == "table":
            rows = block["rows"]
            table = document.add_table(rows=len(rows), cols=len(rows[0]))
            for row_index, row in enumerate(rows):
                for column_index, text in enumerate(row):
                    paragraph = table.cell(row_index, column_index).paragraphs[0]
                    add_inline_code_text(paragraph, text)
            _format_table(table, geometry, usable_width)
            created.append(table._element)
        else:
            raise ValueError(f"未知内容块：{block_type}")
    return created


def audit_inserted_content(
    output_path: Path,
    expected: list[str],
    *,
    target_tag: str | None,
    expected_table_count: int,
) -> None:
    document = Document(output_path)
    root = (
        find_content_control_by_tag(document, target_tag)
        if target_tag
        else document._element
    )
    actual = [
        "".join(
            element.text or "" for element in paragraph.iter(qn("w:t"))
        ).strip()
        for paragraph in root.iter(qn("w:p"))
    ]
    normalized_expected = [
        re.sub(r"`([^`]+)`", r"\1", item) for item in expected if item
    ]
    missing = [item for item in normalized_expected if item not in actual]
    if missing:
        preview = "\n".join(missing[:10])
        raise RuntimeError(
            f"插入内容校验失败，缺少 {len(missing)} 项：\n{preview}"
        )

    heading_texts = []
    for paragraph_xml in root.iter(qn("w:p")):
        paragraph = Paragraph(paragraph_xml, document._body)
        if paragraph.style.name in {"Heading 2", "Heading 3"}:
            heading_texts.append(paragraph.text.strip())
    required_headings = {
        "设备用途与组成",
        "功能要求",
        "性能要求",
        "接口要求",
        "样机一（AIS 主板）",
        "样机二（带机箱整机）",
        "物理特性",
        "软件要求",
        "六性要求",
        "环境适应性要求",
    }
    if not required_headings.issubset(set(heading_texts)):
        raise RuntimeError("标题层级校验失败。")

    if target_tag:
        control_text = "".join(
            element.text or "" for element in root.iter(qn("w:t"))
        )
        if "单击此处输入文字" in control_text:
            raise RuntimeError("控件占位文字仍然存在。")
        actual_table_count = len(list(root.iter(qn("w:tbl"))))
        if actual_table_count != expected_table_count:
            raise RuntimeError(
                f"控件内表格数量校验失败：应有 {expected_table_count} 个，"
                f"实际为 {actual_table_count} 个。"
            )
        for table_xml in root.iter(qn("w:tbl")):
            for paragraph_xml in table_xml.iter(qn("w:p")):
                paragraph = Paragraph(paragraph_xml, document._body)
                if paragraph.style.name != "表格文字":
                    raise RuntimeError(
                        "表格样式校验失败：存在未使用“表格文字”样式的单元格段落。"
                    )


def fill_requirements(
    input_docx: Path,
    markdown_path: Path,
    output_docx: Path,
    *,
    skill_root: Path,
    target_tag: str | None = None,
) -> FillSummary:
    blocks, expected = parse_requirements_section(markdown_path)
    document = Document(input_docx)
    geometry = load_table_geometry(skill_root)
    created = make_blocks(document, blocks, geometry)

    if target_tag:
        content_control = find_content_control_by_tag(document, target_tag)
        replace_content_control_contents(content_control, created)
    else:
        placeholder = _find_requirement_placeholder(document)
        for element in created:
            placeholder.addprevious(element)
        placeholder.getparent().remove(placeholder)
    _set_update_fields(document, enabled=not bool(target_tag))

    output_docx.parent.mkdir(parents=True, exist_ok=True)
    save_targeted_package(
        document,
        input_docx,
        output_docx,
        include_images=False,
        include_relationships=False,
        include_numbering=True,
        include_settings=True,
    )
    table_count = sum(block["type"] == "table" for block in blocks)
    audit_inserted_content(
        output_docx,
        expected,
        target_tag=target_tag,
        expected_table_count=table_count,
    )
    return FillSummary(
        profile="requirements",
        target_tag=target_tag,
        output=output_docx,
        blocks=len(blocks),
        tables=table_count,
    )
