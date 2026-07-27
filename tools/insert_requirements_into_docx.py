from __future__ import annotations

import argparse
import importlib.util
import re
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips
from docx.text.paragraph import Paragraph


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def load_table_geometry(skill_root: Path):
    module_path = skill_root / "scripts" / "table_geometry.py"
    spec = importlib.util.spec_from_file_location("table_geometry", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载表格几何工具：{module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def clean_markdown_text(text: str) -> str:
    return text.replace(r"\-", "-").strip()


def add_inline_text(paragraph, text: str) -> None:
    """Add plain text while retaining Markdown inline-code emphasis."""
    text = clean_markdown_text(text)
    parts = re.split(r"(`[^`]+`)", text)
    for part in parts:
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


def parse_markdown_section(markdown_path: Path):
    lines = markdown_path.read_text(encoding="utf-8-sig").splitlines()
    start = next(
        i for i, line in enumerate(lines) if re.match(r"^#\s+3\.\s*技术要求\s*$", line)
    )
    end = next(
        i
        for i, line in enumerate(lines[start + 1 :], start + 1)
        if re.match(r"^#\s+4\.\s*", line)
    )

    section = lines[start + 1 : end]
    blocks: list[dict] = []
    expected: list[str] = []
    i = 0
    while i < len(section):
        raw = section[i]
        line = raw.strip()
        if not line:
            i += 1
            continue

        heading = re.match(r"^(#{2,6})\s+(.+?)\s*$", line)
        if heading:
            source_level = len(heading.group(1))
            raw_title = clean_markdown_text(heading.group(2))
            numbered_title = re.match(r"^(\d+(?:\.\d+)*)\s+(.+)$", raw_title)
            source_number = numbered_title.group(1) if numbered_title else None
            title = numbered_title.group(2) if numbered_title else raw_title
            # Markdown H2 becomes Word Heading 2 because "需求分析" is Heading 1.
            word_level = source_level
            blocks.append(
                {
                    "type": "heading",
                    "level": word_level,
                    "text": title,
                    "source_number": source_number,
                }
            )
            expected.append(title)
            i += 1
            continue

        if line.startswith("|"):
            table_lines = []
            while i < len(section) and section[i].strip().startswith("|"):
                table_lines.append(section[i].strip())
                i += 1
            rows = []
            for table_line in table_lines:
                cells = [
                    clean_markdown_text(cell)
                    for cell in table_line.strip("|").split("|")
                ]
                if all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells):
                    continue
                rows.append(cells)
                expected.extend(cells)
            blocks.append({"type": "table", "rows": rows})
            continue

        numbered = re.match(r"^\d+\.\s+(.+)$", line)
        if numbered:
            items = []
            while i < len(section):
                item_match = re.match(r"^\d+\.\s+(.+)$", section[i].strip())
                if not item_match:
                    break
                text = clean_markdown_text(item_match.group(1))
                items.append(text)
                expected.append(text)
                i += 1
            blocks.append({"type": "numbered_list", "items": items})
            continue

        bullet = re.match(r"^-\s+(.+)$", line)
        if bullet:
            items = []
            while i < len(section):
                item_match = re.match(r"^-\s+(.+)$", section[i].strip())
                if not item_match:
                    break
                text = clean_markdown_text(item_match.group(1))
                items.append(text)
                expected.append(text)
                i += 1
            blocks.append({"type": "bullet_list", "items": items})
            continue

        paragraph_lines = [line]
        i += 1
        while i < len(section) and section[i].strip():
            candidate = section[i].strip()
            if (
                re.match(r"^#{2,6}\s+", candidate)
                or candidate.startswith("|")
                or re.match(r"^\d+\.\s+", candidate)
                or re.match(r"^-\s+", candidate)
            ):
                break
            paragraph_lines.append(candidate)
            i += 1
        text = clean_markdown_text(" ".join(paragraph_lines))
        blocks.append({"type": "paragraph", "text": text})
        expected.append(text)

    return blocks, expected


def next_id(elements, attr_name: str) -> int:
    values = [
        int(element.get(qn(attr_name)))
        for element in elements
        if element.get(qn(attr_name)) is not None
    ]
    return max(values, default=0) + 1


def add_numbering_instance(numbering, abstract_num_id: int) -> int:
    num_id = next_id(numbering.findall(qn("w:num")), "w:numId")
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


def add_plain_numbering_instance(
    numbering, abstract_num_id: int, *, restart_level: int | None = None
) -> int:
    num_id = next_id(numbering.findall(qn("w:num")), "w:numId")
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


def add_heading_group_numbering(numbering, parent_number: str) -> int:
    """Create a Heading 3 counter whose visible parent number is fixed."""
    template = None
    for item in numbering.findall(qn("w:abstractNum")):
        if item.get(qn("w:abstractNumId")) == "4":
            template = item
            break
    if template is None:
        raise RuntimeError("未找到模板的三级标题编号定义。")

    abstract = deepcopy(template)
    abstract_id = next_id(
        numbering.findall(qn("w:abstractNum")), "w:abstractNumId"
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
    return add_plain_numbering_instance(numbering, abstract_id, restart_level=2)


def add_bullet_abstract(numbering) -> int:
    abstract_id = next_id(
        numbering.findall(qn("w:abstractNum")), "w:abstractNumId"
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

    p_pr = OxmlElement("w:pPr")
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "720")
    ind.set(qn("w:hanging"), "360")
    p_pr.append(ind)
    level.append(p_pr)

    r_pr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Arial")
    fonts.set(qn("w:hAnsi"), "Arial")
    fonts.set(qn("w:eastAsia"), "Arial")
    r_pr.append(fonts)
    level.append(r_pr)
    abstract.append(level)
    numbering.insert(0, abstract)
    return abstract_id


def set_paragraph_numbering(paragraph, num_id: int) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    num_pr = p_pr.find(qn("w:numPr"))
    if num_pr is None:
        num_pr = OxmlElement("w:numPr")
        p_pr.append(num_pr)
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), "0")
    num_id_element = OxmlElement("w:numId")
    num_id_element.set(qn("w:val"), str(num_id))
    num_pr.append(ilvl)
    num_pr.append(num_id_element)
    paragraph.paragraph_format.left_indent = Twips(720)
    paragraph.paragraph_format.first_line_indent = Twips(-360)


def add_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def clear_run_font_overrides(run) -> None:
    """Let the paragraph style control typeface and size."""
    r_pr = run._element.rPr
    if r_pr is None:
        return
    for tag in ("w:rFonts", "w:sz", "w:szCs"):
        element = r_pr.find(qn(tag))
        if element is not None:
            r_pr.remove(element)


def choose_table_weights(rows: list[list[str]]) -> list[float]:
    cols = len(rows[0])
    if cols == 2:
        return [0.28, 0.72]
    if cols == 3:
        return [0.16, 0.16, 0.68]
    if cols == 4:
        return [0.18, 0.31, 0.18, 0.33]
    if cols == 6:
        return [0.12, 0.20, 0.29, 0.16, 0.11, 0.12]
    return [1.0] * cols


def format_table(table, geometry, usable_width: int) -> None:
    rows = table.rows
    cols = len(rows[0].cells)
    weights = choose_table_weights([[cell.text for cell in row.cells] for row in rows])
    widths = geometry.column_widths_from_weights(weights, usable_width)
    geometry.apply_table_geometry(
        table,
        widths,
        table_width_dxa=usable_width,
        indent_dxa=None,
        cell_margins_dxa={"top": 90, "bottom": 90, "start": 100, "end": 100},
    )
    table.style = "Table Grid"
    add_repeat_table_header(rows[0])

    centered_body_columns = {
        2: {0},
        3: {0, 1},
        4: {0, 2},
        6: {0, 1, 4, 5},
    }.get(cols, set())
    for row_index, row in enumerate(rows):
        for col_index, cell in enumerate(row.cells):
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index == 0:
                shade_cell(cell, "D9E2F3")
            for paragraph in cell.paragraphs:
                paragraph.style = "表格文字"
                paragraph.paragraph_format.first_line_indent = None
                paragraph.paragraph_format.left_indent = None
                paragraph.paragraph_format.space_before = None
                paragraph.paragraph_format.space_after = None
                paragraph.paragraph_format.line_spacing = None
                if row_index == 0:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                elif col_index in centered_body_columns:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    clear_run_font_overrides(run)
                    run.bold = row_index == 0


def set_update_fields(document: Document, enabled: bool = True) -> None:
    settings = document.settings._element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true" if enabled else "false")


def find_requirement_placeholder(document: Document):
    body = document._element.body
    found_heading = False
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            text = "".join(
                text_element.text or ""
                for text_element in child.iter(qn("w:t"))
            )
            style = child.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            style_id = style.get(qn("w:val")) if style is not None else ""
            if text.strip() == "需求分析" and style_id == document.styles["Heading 1"].style_id:
                found_heading = True
                continue
        if found_heading and child.tag == qn("w:sdt"):
            placeholder_text = "".join(
                text_element.text or ""
                for text_element in child.iter(qn("w:t"))
            ).strip()
            if "单击此处输入文字" in placeholder_text:
                return child
    raise RuntimeError("未找到“需求分析”后的正文占位控件。")


def find_content_control_by_tag(document: Document, target_tag: str):
    """Return the one content control whose w:tag exactly matches target_tag."""
    matches = []
    discovered = []
    for sdt in document._element.iter(qn("w:sdt")):
        sdt_pr = sdt.find(qn("w:sdtPr"))
        tag_element = sdt_pr.find(qn("w:tag")) if sdt_pr is not None else None
        alias_element = (
            sdt_pr.find(qn("w:alias")) if sdt_pr is not None else None
        )
        tag = tag_element.get(qn("w:val"), "") if tag_element is not None else ""
        alias = (
            alias_element.get(qn("w:val"), "") if alias_element is not None else ""
        )
        if tag:
            discovered.append(f"{tag}（{alias or '无标题'}）")
        if tag == target_tag:
            matches.append(sdt)

    if len(matches) != 1:
        controls = "、".join(discovered) if discovered else "未发现带 Tag 的控件"
        raise RuntimeError(
            f"Tag 为 {target_tag!r} 的内容控件应当恰好有 1 个，"
            f"实际找到 {len(matches)} 个。当前控件：{controls}"
        )
    return matches[0]


def replace_content_control_contents(content_control, created) -> None:
    """Replace only w:sdtContent, preserving the reusable content control."""
    sdt_content = content_control.find(qn("w:sdtContent"))
    if sdt_content is None:
        sdt_content = OxmlElement("w:sdtContent")
        content_control.append(sdt_content)
    for child in list(sdt_content):
        sdt_content.remove(child)
    for element in created:
        sdt_content.append(element)

    # Once real content is present, Word must no longer treat it as placeholder text.
    sdt_pr = content_control.find(qn("w:sdtPr"))
    if sdt_pr is not None:
        showing_placeholder = sdt_pr.find(qn("w:showingPlcHdr"))
        if showing_placeholder is not None:
            sdt_pr.remove(showing_placeholder)


def make_blocks(document: Document, blocks, geometry):
    created = []
    numbering = document.part.numbering_part.element
    bullet_abstract_id = add_bullet_abstract(numbering)
    decimal_abstract_id = 2  # Template's existing decimal "%1." definition.
    heading_group_num_ids: dict[str, int] = {}
    usable_width = geometry.section_content_width_dxa(document.sections[-1])

    for block in blocks:
        block_type = block["type"]
        if block_type == "heading":
            level = block["level"]
            if level > 4:
                level = 4
            paragraph = document.add_paragraph(style=f"Heading {level}")
            if level == 3 and block.get("source_number"):
                parent_number = block["source_number"].rsplit(".", 1)[0]
                num_id = heading_group_num_ids.get(parent_number)
                if num_id is None:
                    num_id = add_heading_group_numbering(numbering, parent_number)
                    heading_group_num_ids[parent_number] = num_id
                set_paragraph_numbering(paragraph, num_id)
                num_pr = paragraph._p.get_or_add_pPr().find(qn("w:numPr"))
                if num_pr is not None:
                    ilvl = num_pr.find(qn("w:ilvl"))
                    if ilvl is not None:
                        ilvl.set(qn("w:val"), "2")
                paragraph.paragraph_format.left_indent = None
                paragraph.paragraph_format.first_line_indent = None
                paragraph.add_run(" ")
            add_inline_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type == "paragraph":
            paragraph = document.add_paragraph(style="Normal")
            add_inline_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type in {"numbered_list", "bullet_list"}:
            abstract_id = (
                decimal_abstract_id
                if block_type == "numbered_list"
                else bullet_abstract_id
            )
            num_id = add_numbering_instance(numbering, abstract_id)
            for item in block["items"]:
                paragraph = document.add_paragraph(style="Normal")
                set_paragraph_numbering(paragraph, num_id)
                add_inline_text(paragraph, item)
                created.append(paragraph._element)
        elif block_type == "table":
            rows = block["rows"]
            table = document.add_table(rows=len(rows), cols=len(rows[0]))
            for row_index, row in enumerate(rows):
                for col_index, text in enumerate(row):
                    cell = table.cell(row_index, col_index)
                    paragraph = cell.paragraphs[0]
                    add_inline_text(paragraph, text)
            format_table(table, geometry, usable_width)
            created.append(table._element)
        else:
            raise ValueError(f"未知内容块：{block_type}")
    return created


def audit_inserted_content(
    output_path: Path,
    expected: list[str],
    *,
    target_tag: str | None = None,
    expected_table_count: int | None = None,
) -> None:
    document = Document(output_path)
    audit_root = (
        find_content_control_by_tag(document, target_tag)
        if target_tag
        else document._element
    )
    actual = []
    for paragraph_xml in audit_root.iter(qn("w:p")):
        actual.append(
            "".join(
                text_element.text or ""
                for text_element in paragraph_xml.iter(qn("w:t"))
            ).strip()
        )
    normalized_expected = [
        re.sub(r"`([^`]+)`", r"\1", item)
        for item in expected
        if item
    ]
    missing = [item for item in normalized_expected if item not in actual]
    if missing:
        preview = "\n".join(missing[:10])
        raise RuntimeError(f"插入内容校验失败，缺少 {len(missing)} 项：\n{preview}")

    heading_texts = []
    for paragraph_xml in audit_root.iter(qn("w:p")):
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
            text_element.text or ""
            for text_element in audit_root.iter(qn("w:t"))
        )
        if "单击此处输入文字" in control_text:
            raise RuntimeError("控件占位文字仍然存在。")
        if expected_table_count is not None:
            actual_table_count = len(list(audit_root.iter(qn("w:tbl"))))
            if actual_table_count != expected_table_count:
                raise RuntimeError(
                    f"控件内表格数量校验失败：应有 {expected_table_count} 个，"
                    f"实际为 {actual_table_count} 个。"
                )
        for table_xml in audit_root.iter(qn("w:tbl")):
            for paragraph_xml in table_xml.iter(qn("w:p")):
                paragraph = Paragraph(paragraph_xml, document._body)
                if paragraph.style.name != "表格文字":
                    raise RuntimeError(
                        "表格样式校验失败：存在未使用“表格文字”样式的单元格段落。"
                    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("input_markdown", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--skill-root", required=True, type=Path)
    parser.add_argument(
        "--target-tag",
        help="Replace the contents of this rich-text content control and keep it reusable.",
    )
    args = parser.parse_args()

    blocks, expected = parse_markdown_section(args.input_markdown)
    document = Document(args.input_docx)
    geometry = load_table_geometry(args.skill_root)
    created = make_blocks(document, blocks, geometry)

    if args.target_tag:
        content_control = find_content_control_by_tag(document, args.target_tag)
        replace_content_control_contents(content_control, created)
    else:
        placeholder = find_requirement_placeholder(document)
        for element in created:
            placeholder.addprevious(element)
        placeholder.getparent().remove(placeholder)
    # This template contains a large TOC/reference-control structure that can make
    # Word stall when automatic field updating is forced during open. The inserted
    # Heading 2/3 paragraphs remain available for a manual TOC update in Word.
    set_update_fields(document, enabled=not bool(args.target_tag))

    args.output_docx.parent.mkdir(parents=True, exist_ok=True)
    document.save(args.output_docx)
    audit_inserted_content(
        args.output_docx,
        expected,
        target_tag=args.target_tag,
        expected_table_count=sum(
            1 for block in blocks if block["type"] == "table"
        ),
    )
    print(
        f"已生成：{args.output_docx}\n"
        f"内容块：{len(blocks)}；校验文本项：{len(expected)}"
    )


if __name__ == "__main__":
    main()
