from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Emu, Inches
from docx.table import Table

from ..controls import (
    ensure_styles,
    ensure_rich_text_content_control,
    find_content_controls_by_tag,
    find_content_control_by_tag,
    matching_preceding_heading,
    paragraph_style_id,
    paragraph_text,
    replace_content_control_contents,
)
from ..markdown import normalize_image_source, parse_generic_markdown
from ..models import Block, FillSummary
from ..numbering import (
    add_scoped_heading_numbering,
    drop_unused_scoped_heading_numbering,
    find_template_heading_numbering,
    find_parent_heading_number,
    set_paragraph_numbering,
    find_template_heading_numbering_for_content_control,
    validate_scoped_heading_numbering,
)
from ..package_io import (
    drop_replaced_image_relationships,
    embedded_image_relationship_ids,
    save_targeted_package,
)
from ..rendering import (
    add_plain_text,
    set_inline_shape_alt_text,
    usable_document_width,
)


MANUAL_HEADING_NUMBER_RE = re.compile(
    r"^\s*\d+(?:\.\d+)+(?:\u3000|\s)+"
)
MARKDOWN_TABLE_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def add_markdown_table_cell_text(paragraph, text: str) -> None:
    """Render the limited inline formatting allowed in Markdown table cells."""
    position = 0
    for match in MARKDOWN_TABLE_BOLD_RE.finditer(text):
        if match.start() > position:
            add_plain_text(paragraph, text[position : match.start()])
        run = paragraph.add_run(match.group(1))
        run.bold = True
        position = match.end()
    if position < len(text):
        add_plain_text(paragraph, text[position:])


def add_markdown_table(
    document: DocumentObject,
    rows: list[list[str]],
    table_style: str,
    cell_style: str | None,
    usable_width: int,
) -> Table:
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = table_style
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    column_width = Emu(usable_width // len(rows[0]))

    for row_index, row in enumerate(rows):
        for column_index, text in enumerate(row):
            cell = table.cell(row_index, column_index)
            cell.width = column_width
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            if cell_style:
                paragraph.style = cell_style
            add_markdown_table_cell_text(paragraph, text)
    return table


def fit_image_extent(
    width: int,
    height: int,
    *,
    max_width: int,
    max_height: int | None,
) -> tuple[int, int]:
    """Fit an image inside both limits without enlarging or changing its ratio."""
    if width <= 0 or height <= 0:
        raise ValueError("图片尺寸必须大于 0")
    if max_width <= 0:
        raise ValueError("图片最大宽度必须大于 0")
    if max_height is not None and max_height <= 0:
        raise ValueError("图片最大高度必须大于 0")

    scale = min(1.0, max_width / width)
    if max_height is not None:
        scale = min(scale, max_height / height)
    return int(width * scale), int(height * scale)


def make_blocks(
    document: DocumentObject,
    blocks: list[Block],
    markdown_path: Path,
    *,
    normal_style: str,
    figure_caption_style: str,
    table_caption_style: str,
    table_style: str,
    table_cell_style: str | None,
    image_alignment: str,
    max_image_width_percent: int,
    max_image_height_inches: float | None,
    heading_num_ids: dict[int, int],
) -> tuple[list, dict[str, int]]:
    created = []
    usable_width = usable_document_width(document)
    max_image_width = usable_width * max_image_width_percent // 100
    max_image_height = (
        int(Inches(max_image_height_inches))
        if max_image_height_inches is not None
        else None
    )
    alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }[image_alignment]
    counts = {"images": 0, "figure_captions": 0, "table_captions": 0}

    for block_index, block in enumerate(blocks):
        block_type = block["type"]
        if block_type == "heading":
            level = min(block["level"], 9)
            paragraph = document.add_paragraph(style=f"Heading {level}")
            if level in heading_num_ids:
                set_paragraph_numbering(
                    paragraph,
                    heading_num_ids[level],
                    level=level - 1,
                )
            add_plain_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type == "paragraph":
            paragraph = document.add_paragraph(style=normal_style)
            add_plain_text(paragraph, block["text"])
            created.append(paragraph._element)
        elif block_type == "image":
            image_path = normalize_image_source(block["source"], markdown_path)
            paragraph = document.add_paragraph(style=normal_style)
            paragraph.alignment = alignment
            if (
                block_index + 1 < len(blocks)
                and blocks[block_index + 1]["type"] == "figure_caption"
            ):
                paragraph.paragraph_format.keep_with_next = True
            run = paragraph.add_run()
            inline_shape = run.add_picture(str(image_path))
            fitted_width, fitted_height = fit_image_extent(
                int(inline_shape.width),
                int(inline_shape.height),
                max_width=max_image_width,
                max_height=max_image_height,
            )
            if (
                fitted_width != int(inline_shape.width)
                or fitted_height != int(inline_shape.height)
            ):
                inline_shape.width = Emu(fitted_width)
                inline_shape.height = Emu(fitted_height)
            alt_text = block.get("alt") or block.get("caption") or image_path.stem
            set_inline_shape_alt_text(inline_shape, alt_text, image_path.name)
            created.append(paragraph._element)
            counts["images"] += 1
        elif block_type == "figure_caption":
            paragraph = document.add_paragraph(style=figure_caption_style)
            add_plain_text(paragraph, block["text"])
            created.append(paragraph._element)
            counts["figure_captions"] += 1
        elif block_type == "table_caption":
            paragraph = document.add_paragraph(style=table_caption_style)
            add_plain_text(paragraph, block["text"])
            created.append(paragraph._element)
            counts["table_captions"] += 1
        elif block_type == "table":
            table = add_markdown_table(
                document,
                block["rows"],
                table_style,
                table_cell_style,
                usable_width,
            )
            created.append(table._element)
        else:
            raise ValueError(f"未知 Markdown 内容块：{block_type}")
    return created, counts


def audit_output(
    output_path: Path,
    target_tag: str,
    blocks: list[Block],
    *,
    normal_style: str,
    figure_caption_style: str,
    table_caption_style: str,
    reused_heading_block: Block | None,
    scoped_parent_number: str | None,
    scoped_heading_start_level: int | None,
    scoped_heading_max_level: int | None,
    scoped_heading_num_id: int | None,
    template_heading_num_ids: dict[int, int] | None,
    heading_num_ids: dict[int, int],
    max_image_width_percent: int,
    max_image_height_inches: float | None,
) -> None:
    document = Document(output_path)
    max_image_width = (
        usable_document_width(document) * max_image_width_percent // 100
    )
    max_image_height = (
        int(Inches(max_image_height_inches))
        if max_image_height_inches is not None
        else None
    )
    control = find_content_control_by_tag(document, target_tag)
    content = control.find(qn("w:sdtContent"))
    if content is None:
        raise RuntimeError(f"内容控件 {target_tag!r} 缺少 w:sdtContent")

    direct_blocks = [
        child for child in content if child.tag in {qn("w:p"), qn("w:tbl")}
    ]
    if len(direct_blocks) != len(blocks):
        raise RuntimeError(
            f"内容块数量校验失败：期望 {len(blocks)}，实际 {len(direct_blocks)}"
        )

    style_ids = {
        name: document.styles[name].style_id
        for name in {normal_style, figure_caption_style, table_caption_style}
    }
    image_count = 0
    for expected, actual in zip(blocks, direct_blocks):
        block_type = expected["type"]
        if block_type == "table":
            if actual.tag != qn("w:tbl"):
                raise RuntimeError("Markdown 表格未生成 Word 表格")
            continue
        if actual.tag != qn("w:p"):
            raise RuntimeError(f"{block_type} 未生成 Word 段落")

        actual_text = paragraph_text(actual)
        if block_type != "image" and actual_text != expected["text"]:
            raise RuntimeError(
                f"文本校验失败：期望 {expected['text']!r}，实际 {actual_text!r}"
            )
        if (
            block_type == "heading"
            and MANUAL_HEADING_NUMBER_RE.match(actual_text)
        ):
            raise RuntimeError(
                f"Heading {expected['level']} 标题文本不得手写章节编号"
            )

        if block_type == "heading":
            expected_style = document.styles[
                f"Heading {min(expected['level'], 9)}"
            ].style_id
        elif block_type == "figure_caption":
            expected_style = style_ids[figure_caption_style]
        elif block_type == "table_caption":
            expected_style = style_ids[table_caption_style]
        else:
            expected_style = style_ids[normal_style]
        actual_style = paragraph_style_id(actual)
        normal_can_be_implicit = (
            block_type in {"paragraph", "image"}
            and normal_style == "Normal"
            and actual_style in {None, expected_style}
        )
        if not normal_can_be_implicit and actual_style != expected_style:
            raise RuntimeError(
                f"{block_type} 样式校验失败：期望 {expected_style!r}，"
                f"实际 {actual_style!r}"
            )

        if block_type == "image":
            drawings = list(actual.iter(qn("w:drawing")))
            inline = list(actual.iter(qn("wp:inline")))
            if len(drawings) != 1 or len(inline) != 1:
                raise RuntimeError("图片必须以一个行内 wp:inline 对象插入")
            extent = inline[0].find(qn("wp:extent"))
            if extent is None:
                raise RuntimeError("图片缺少 wp:extent 尺寸")
            actual_width = int(extent.get("cx"))
            actual_height = int(extent.get("cy"))
            if actual_width > max_image_width:
                raise RuntimeError("图片宽度超过配置上限")
            if (
                max_image_height is not None
                and actual_height > max_image_height
            ):
                raise RuntimeError("图片高度超过配置上限")
            blip = actual.find(".//" + qn("a:blip"))
            relationship_id = (
                blip.get(qn("r:embed")) if blip is not None else None
            )
            if not relationship_id or relationship_id not in document.part.rels:
                raise RuntimeError("图片关系不存在或已损坏")
            image_count += 1

    expected_images = sum(block["type"] == "image" for block in blocks)
    if image_count != expected_images:
        raise RuntimeError(
            f"图片数量校验失败：期望 {expected_images}，实际 {image_count}"
        )

    if scoped_heading_num_id is not None:
        if scoped_heading_start_level is None or scoped_heading_max_level is None:
            raise RuntimeError("作用域标题编号审计参数不完整")
        heading_style_ids = {
            level: document.styles[f"Heading {level}"].style_id
            for level in range(
                scoped_heading_start_level,
                scoped_heading_max_level + 1,
            )
        }
        validate_scoped_heading_numbering(
            document.part.numbering_part.element,
            scoped_heading_num_id,
            scoped_parent_number,
            heading_style_ids,
            start_level=scoped_heading_start_level,
            max_level=scoped_heading_max_level,
        )

    if template_heading_num_ids is not None:
        start_level = min(template_heading_num_ids)
        max_level = max(template_heading_num_ids)
        resolved_template_num_ids = find_template_heading_numbering(
            document,
            start_level=start_level,
            max_level=max_level,
        )
        if resolved_template_num_ids != template_heading_num_ids:
            raise RuntimeError("模板标题编号审计结果与填充时不一致")

    for expected, actual in zip(blocks, direct_blocks):
        if expected["type"] != "heading":
            continue
        level = min(expected["level"], 9)
        expected_num_id = heading_num_ids.get(level)
        number_properties = actual.find(
            qn("w:pPr") + "/" + qn("w:numPr")
        )
        if expected_num_id is None:
            if number_properties is not None:
                raise RuntimeError(
                    f"Heading {level} 不应包含段落级编号实例"
                )
            continue
        level_element = (
            number_properties.find(qn("w:ilvl"))
            if number_properties is not None
            else None
        )
        number_id = (
            number_properties.find(qn("w:numId"))
            if number_properties is not None
            else None
        )
        if number_id is not None and number_id.get(qn("w:val")) == "0":
            raise RuntimeError(
                f"Heading {level} 不得使用 numId=0 禁用自动编号"
            )
        if (
            level_element is None
            or level_element.get(qn("w:val")) != str(level - 1)
            or number_id is None
            or number_id.get(qn("w:val")) != str(expected_num_id)
        ):
            raise RuntimeError(
                f"Heading {level} 未绑定模板要求的编号实例"
            )

    if reused_heading_block is not None and not matching_preceding_heading(
        document,
        control,
        reused_heading_block,
        f"Heading {min(reused_heading_block['level'], 9)}",
    ):
        raise RuntimeError("复用的控件前置标题在输出文档中未通过校验")


def audit_output_multiple(
    output_path: Path,
    target_tag: str,
    blocks: list[Block],
    *,
    normal_style: str,
    figure_caption_style: str,
    table_caption_style: str,
    reused_heading_block: Block | None,
    scoped_parent_number: str | None,
    scoped_heading_start_level: int | None,
    scoped_heading_max_level: int | None,
    scoped_heading_num_id: int | None,
    template_heading_num_ids: dict[int, int] | None,
    heading_num_ids: dict[int, int],
    max_image_width_percent: int,
    max_image_height_inches: float | None,
    expected_control_count: int,
) -> None:
    """Audit identical Markdown output in all matching controls."""
    document = Document(output_path)
    controls = find_content_controls_by_tag(document, target_tag)
    if len(controls) != expected_control_count:
        raise RuntimeError(
            f"Tag {target_tag!r} output count mismatch: expected "
            f"{expected_control_count}, actual {len(controls)}"
        )
    max_image_width = usable_document_width(document) * max_image_width_percent // 100
    max_image_height = (
        int(Inches(max_image_height_inches))
        if max_image_height_inches is not None else None
    )
    style_ids = {
        name: document.styles[name].style_id
        for name in {normal_style, figure_caption_style, table_caption_style}
    }
    expected_images = sum(block["type"] == "image" for block in blocks)
    for control in controls:
        ensure_rich_text_content_control(control, target_tag)
        content = control.find(qn("w:sdtContent"))
        if content is None:
            raise RuntimeError(f"Content control {target_tag!r} lacks w:sdtContent")
        direct_blocks = [
            child for child in content if child.tag in {qn("w:p"), qn("w:tbl")}
        ]
        if len(direct_blocks) != len(blocks):
            raise RuntimeError("Markdown content block count mismatch")
        image_count = 0
        for expected, actual in zip(blocks, direct_blocks):
            block_type = expected["type"]
            if block_type == "table":
                if actual.tag != qn("w:tbl"):
                    raise RuntimeError("Markdown table was not rendered as Word table")
                continue
            if actual.tag != qn("w:p"):
                raise RuntimeError("Markdown block was not rendered as paragraph")
            actual_text = paragraph_text(actual)
            if block_type != "image" and actual_text != expected["text"]:
                raise RuntimeError("Markdown text audit failed")
            if block_type == "heading" and MANUAL_HEADING_NUMBER_RE.match(actual_text):
                raise RuntimeError("Markdown heading contains manual numbering")
            if block_type == "heading":
                expected_style = document.styles[
                    f"Heading {min(expected['level'], 9)}"
                ].style_id
            elif block_type == "figure_caption":
                expected_style = style_ids[figure_caption_style]
            elif block_type == "table_caption":
                expected_style = style_ids[table_caption_style]
            else:
                expected_style = style_ids[normal_style]
            actual_style = paragraph_style_id(actual)
            normal_can_be_implicit = (
                block_type in {"paragraph", "image"}
                and normal_style == "Normal"
                and actual_style in {None, expected_style}
            )
            if not normal_can_be_implicit and actual_style != expected_style:
                raise RuntimeError("Markdown paragraph style audit failed")
            if block_type == "image":
                inline = list(actual.iter(qn("wp:inline")))
                drawings = list(actual.iter(qn("w:drawing")))
                if len(drawings) != 1 or len(inline) != 1:
                    raise RuntimeError("Markdown image must use one wp:inline")
                extent = inline[0].find(qn("wp:extent"))
                if extent is None:
                    raise RuntimeError("Markdown image lacks extent")
                if int(extent.get("cx")) > max_image_width:
                    raise RuntimeError("Markdown image exceeds width limit")
                if max_image_height is not None and int(extent.get("cy")) > max_image_height:
                    raise RuntimeError("Markdown image exceeds height limit")
                blip = actual.find(".//" + qn("a:blip"))
                relationship_id = blip.get(qn("r:embed")) if blip is not None else None
                if not relationship_id or relationship_id not in document.part.rels:
                    raise RuntimeError("Markdown image relationship is missing")
                image_count += 1
        if image_count != expected_images:
            raise RuntimeError("Markdown image count audit failed")
        for expected, actual in zip(blocks, direct_blocks):
            if expected["type"] != "heading":
                continue
            level = min(expected["level"], 9)
            expected_num_id = heading_num_ids.get(level)
            number_properties = actual.find(qn("w:pPr") + "/" + qn("w:numPr"))
            if expected_num_id is None:
                if number_properties is not None:
                    raise RuntimeError("Unexpected numbering on Markdown heading")
                continue
            level_element = number_properties.find(qn("w:ilvl")) if number_properties is not None else None
            number_id = number_properties.find(qn("w:numId")) if number_properties is not None else None
            if (
                level_element is None
                or level_element.get(qn("w:val")) != str(level - 1)
                or number_id is None
                or number_id.get(qn("w:val")) != str(expected_num_id)
            ):
                raise RuntimeError("Markdown heading numbering audit failed")
        if reused_heading_block is not None and not matching_preceding_heading(
            document,
            control,
            reused_heading_block,
            f"Heading {min(reused_heading_block['level'], 9)}",
        ):
            raise RuntimeError("Reused heading audit failed")
    if scoped_heading_num_id is not None:
        heading_style_ids = {
            level: document.styles[f"Heading {level}"].style_id
            for level in range(scoped_heading_start_level, scoped_heading_max_level + 1)
        }
        validate_scoped_heading_numbering(
            document.part.numbering_part.element,
            scoped_heading_num_id,
            scoped_parent_number,
            heading_style_ids,
            start_level=scoped_heading_start_level,
            max_level=scoped_heading_max_level,
        )
    if template_heading_num_ids is not None:
        start_level = min(template_heading_num_ids)
        max_level = max(template_heading_num_ids)
        if find_template_heading_numbering(
            document,
            start_level=start_level,
            max_level=max_level,
        ) != template_heading_num_ids:
            raise RuntimeError("Template heading numbering audit failed")


def fill_generic(
    input_docx: Path,
    markdown_path: Path,
    output_docx: Path,
    *,
    target_tag: str,
    normal_style: str = "Normal",
    figure_caption_style: str = "标题_图",
    table_caption_style: str = "标题_表",
    table_style: str = "Table Grid",
    table_cell_style: str | None = "表格文字",
    image_alignment: str = "left",
    max_image_width_percent: int = 100,
    max_image_height_inches: float | None = None,
    keep_leading_heading: bool = False,
    all_matches: bool = False,
) -> FillSummary:
    blocks = parse_generic_markdown(markdown_path)
    if not blocks:
        raise ValueError("Markdown 中没有可填充内容")
    if not 10 <= max_image_width_percent <= 100:
        raise ValueError("图片最大宽度百分比必须在 10 至 100 之间")
    if (
        max_image_height_inches is not None
        and max_image_height_inches <= 0
    ):
        raise ValueError("图片最大高度必须大于 0")
    heading_levels = [
        block["level"]
        for block in blocks
        if block["type"] == "heading"
    ]
    manual_numbered_headings = [
        block["text"]
        for block in blocks
        if (
            block["type"] == "heading"
            and MANUAL_HEADING_NUMBER_RE.match(block["text"])
        )
    ]
    if manual_numbered_headings:
        raise ValueError(
            "Markdown 材料的标题文字不得手写章节编号："
            f"{manual_numbered_headings}"
        )
    invalid_heading_levels = sorted(
        {level for level in heading_levels if not 1 <= level <= 5}
    )
    if invalid_heading_levels:
        raise ValueError(
            "Markdown 材料只支持一级至五级标题，"
            f"实际发现：{invalid_heading_levels}"
        )
    if heading_levels:
        first_heading_level = heading_levels[0]
        current_level = first_heading_level - 1
        for level in heading_levels:
            if level < first_heading_level:
                raise ValueError(
                    "同一内容控件中的标题不得回到外部父标题级别或更高层级"
                )
            if level > current_level + 1:
                raise ValueError(
                    f"标题层级跳跃：Heading {current_level} "
                    f"之后不能直接出现 Heading {level}"
                )
            current_level = level

    document = Document(input_docx)
    required_styles: list[str | None] = [
        normal_style,
        figure_caption_style,
        table_caption_style,
        table_style,
        table_cell_style,
    ]
    required_styles.extend(
        f"Heading {min(block['level'], 9)}"
        for block in blocks
        if block["type"] == "heading"
    )
    ensure_styles(document, required_styles)

    content_controls = (
        find_content_controls_by_tag(document, target_tag)
        if all_matches
        else [find_content_control_by_tag(document, target_tag)]
    )
    if not content_controls:
        raise ValueError(f"Tag {target_tag!r} was not found")
    content_control = content_controls[0]
    for content_control in content_controls:
        ensure_rich_text_content_control(content_control, target_tag)
    scoped_parent_number = None
    scoped_heading_start_level = None
    scoped_heading_max_level = None
    scoped_heading_num_id = None
    template_heading_num_ids: dict[int, int] | None = None
    heading_num_ids: dict[int, int] = {}
    if heading_levels:
        scoped_heading_start_level = heading_levels[0]
        if scoped_heading_start_level == 1:
            template_heading_num_ids = find_template_heading_numbering(
                document,
                start_level=1,
                max_level=5,
            )
            heading_num_ids.update(template_heading_num_ids)
        else:
            parent_level = scoped_heading_start_level - 1
            scoped_parent_number = find_parent_heading_number(
                document,
                content_control,
                parent_level,
            )
            try:
                template_heading_num_ids = (
                    find_template_heading_numbering_for_content_control(
                        document,
                        content_control,
                        start_level=scoped_heading_start_level,
                        max_level=5,
                    )
                )
            except ValueError:
                # Keep the existing isolated numbering behavior for templates
                # whose child heading numbering cannot safely continue.
                scoped_heading_max_level = 5
                heading_style_ids = {
                    level: document.styles[f"Heading {level}"].style_id
                    for level in range(
                        scoped_heading_start_level,
                        scoped_heading_max_level + 1,
                    )
                }
                scoped_heading_num_id = add_scoped_heading_numbering(
                    document.part.numbering_part.element,
                    scoped_parent_number,
                    heading_style_ids,
                    start_level=scoped_heading_start_level,
                    max_level=scoped_heading_max_level,
                )
                heading_num_ids.update(
                    {
                        level: scoped_heading_num_id
                        for level in range(
                            scoped_heading_start_level,
                            scoped_heading_max_level + 1,
                        )
                    }
                )
            else:
                heading_num_ids.update(template_heading_num_ids)

    old_image_relationship_ids = set()
    for content_control in content_controls:
        old_image_relationship_ids.update(
            embedded_image_relationship_ids(content_control)
        )
    reused_heading_block = None
    if (
        not keep_leading_heading
        and blocks
        and blocks[0]["type"] == "heading"
        and matching_preceding_heading(
            document,
            content_control,
            blocks[0],
            f"Heading {min(blocks[0]['level'], 9)}",
        )
    ):
        reused_heading_block = blocks[0]
        blocks = blocks[1:]

    created, counts = make_blocks(
        document,
        blocks,
        markdown_path,
        normal_style=normal_style,
        figure_caption_style=figure_caption_style,
        table_caption_style=table_caption_style,
        table_style=table_style,
        table_cell_style=table_cell_style,
        image_alignment=image_alignment,
        max_image_width_percent=max_image_width_percent,
        max_image_height_inches=max_image_height_inches,
        heading_num_ids=heading_num_ids,
    )
    copied_blocks = [
        [deepcopy(element) for element in created]
        for _ in content_controls
    ]
    for element in created:
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)
    for content_control, control_blocks in zip(content_controls, copied_blocks):
        replace_content_control_contents(content_control, control_blocks)
    removed_scoped_numbering_count = drop_unused_scoped_heading_numbering(
        document
    )
    removed_image_parts = drop_replaced_image_relationships(
        document,
        old_image_relationship_ids,
    )

    output_docx.parent.mkdir(parents=True, exist_ok=True)
    save_targeted_package(
        document,
        input_docx,
        output_docx,
        removed_image_parts=removed_image_parts,
        include_numbering=(
            scoped_heading_num_id is not None
            or removed_scoped_numbering_count > 0
        ),
    )
    audit_function = audit_output_multiple if all_matches else audit_output
    audit_function(
        output_docx,
        target_tag,
        blocks,
        normal_style=normal_style,
        figure_caption_style=figure_caption_style,
        table_caption_style=table_caption_style,
        reused_heading_block=reused_heading_block,
        scoped_parent_number=scoped_parent_number,
        scoped_heading_start_level=(
            scoped_heading_start_level
            if scoped_heading_num_id is not None
            else None
        ),
        scoped_heading_max_level=(
            scoped_heading_max_level
            if scoped_heading_num_id is not None
            else None
        ),
        scoped_heading_num_id=scoped_heading_num_id,
        template_heading_num_ids=template_heading_num_ids,
        heading_num_ids=heading_num_ids,
        max_image_width_percent=max_image_width_percent,
        max_image_height_inches=max_image_height_inches,
        **({"expected_control_count": len(content_controls)} if all_matches else {}),
    )
    return FillSummary(
        profile="generic",
        material_type="markdown",
        target_tag=target_tag,
        output=output_docx,
        blocks=len(blocks),
        images=counts["images"],
        figure_captions=counts["figure_captions"],
        table_captions=counts["table_captions"],
        tables=sum(block["type"] == "table" for block in blocks),
        reused_leading_heading=reused_heading_block is not None,
    )
