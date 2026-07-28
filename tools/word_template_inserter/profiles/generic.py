from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Emu
from docx.table import Table

from ..controls import (
    ensure_styles,
    find_content_control_by_tag,
    matching_preceding_heading,
    paragraph_style_id,
    paragraph_text,
    replace_content_control_contents,
)
from ..markdown import normalize_image_source, parse_generic_markdown
from ..models import Block, FillSummary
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
            add_plain_text(paragraph, text)
    return table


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
) -> tuple[list, dict[str, int]]:
    created = []
    usable_width = usable_document_width(document)
    max_image_width = usable_width * max_image_width_percent // 100
    alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }[image_alignment]
    counts = {"images": 0, "figure_captions": 0, "table_captions": 0}

    for block in blocks:
        block_type = block["type"]
        if block_type == "heading":
            level = min(block["level"], 9)
            paragraph = document.add_paragraph(style=f"Heading {level}")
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
            run = paragraph.add_run()
            inline_shape = run.add_picture(str(image_path))
            if inline_shape.width > max_image_width:
                scale = max_image_width / inline_shape.width
                inline_shape.width = Emu(int(inline_shape.width * scale))
                inline_shape.height = Emu(int(inline_shape.height * scale))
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
) -> None:
    document = Document(output_path)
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

    if reused_heading_block is not None and not matching_preceding_heading(
        document,
        control,
        reused_heading_block,
        f"Heading {min(reused_heading_block['level'], 9)}",
    ):
        raise RuntimeError("复用的控件前置标题在输出文档中未通过校验")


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
    keep_leading_heading: bool = False,
) -> FillSummary:
    blocks = parse_generic_markdown(markdown_path)
    if not blocks:
        raise ValueError("Markdown 中没有可填充内容")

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

    content_control = find_content_control_by_tag(document, target_tag)
    old_image_relationship_ids = embedded_image_relationship_ids(content_control)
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
    )
    replace_content_control_contents(content_control, created)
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
    )
    audit_output(
        output_docx,
        target_tag,
        blocks,
        normal_style=normal_style,
        figure_caption_style=figure_caption_style,
        table_caption_style=table_caption_style,
        reused_heading_block=reused_heading_block,
    )
    return FillSummary(
        profile="generic",
        target_tag=target_tag,
        output=output_docx,
        blocks=len(blocks),
        images=counts["images"],
        figure_captions=counts["figure_captions"],
        table_captions=counts["table_captions"],
        tables=sum(block["type"] == "table" for block in blocks),
        reused_leading_heading=reused_heading_block is not None,
    )
