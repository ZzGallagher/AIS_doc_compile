from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .models import Block


FIGURE_CAPTION_RE = re.compile(
    r"^\(\(\s*(?:(?:图|figure)\s*[:：]\s*)?(.+?)\s*\)\)\s*$",
    re.IGNORECASE,
)
TABLE_CAPTION_RE = re.compile(
    r"^\[\[\s*(?:(?:表|table)\s*[:：]\s*)?(.+?)\s*\]\]\s*$",
    re.IGNORECASE,
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
IMAGE_RE = re.compile(r"^!\[(.*?)\]\((.*)\)\s*$")
# GFM permits one or more hyphens in a delimiter cell.  Keep the whole-cell
# match so ordinary pipe-prefixed prose is not promoted to a table.
TABLE_SEPARATOR_CELL_RE = re.compile(r"^:?-+:?$")


def strip_line(value: str) -> str:
    return value.replace("\u00a0", " ").strip()


def clean_markdown_text(text: str) -> str:
    return text.replace(r"\-", "-").strip()


def split_table_row(line: str) -> list[str]:
    return [strip_line(cell) for cell in strip_line(line).strip("|").split("|")]


def is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    first = strip_line(lines[index])
    second = strip_line(lines[index + 1])
    if not first.startswith("|") or not second.startswith("|"):
        return False
    separator = split_table_row(second)
    return bool(separator) and all(
        TABLE_SEPARATOR_CELL_RE.fullmatch(cell.replace(" ", ""))
        for cell in separator
    )


def is_block_start(lines: list[str], index: int) -> bool:
    line = strip_line(lines[index])
    return bool(
        HEADING_RE.match(line)
        or IMAGE_RE.match(line)
        or FIGURE_CAPTION_RE.match(line)
        or TABLE_CAPTION_RE.match(line)
        or is_table_start(lines, index)
    )


def parse_generic_markdown(markdown_path: Path) -> list[Block]:
    """Parse the controlled Markdown dialect used for general template fields."""
    lines = markdown_path.read_text(encoding="utf-8-sig").splitlines()
    blocks: list[Block] = []
    index = 0

    while index < len(lines):
        line = strip_line(lines[index])
        if not line:
            index += 1
            continue

        heading = HEADING_RE.match(line)
        if heading:
            blocks.append(
                {
                    "type": "heading",
                    "level": len(heading.group(1)),
                    "text": heading.group(2).strip(),
                }
            )
            index += 1
            continue

        image = IMAGE_RE.match(line)
        if image:
            blocks.append(
                {
                    "type": "image",
                    "alt": image.group(1).strip(),
                    "source": image.group(2).strip(),
                }
            )
            index += 1
            continue

        figure_caption = FIGURE_CAPTION_RE.match(line)
        if figure_caption:
            blocks.append(
                {"type": "figure_caption", "text": figure_caption.group(1).strip()}
            )
            index += 1
            continue

        table_caption = TABLE_CAPTION_RE.match(line)
        if table_caption:
            blocks.append(
                {"type": "table_caption", "text": table_caption.group(1).strip()}
            )
            index += 1
            continue

        if is_table_start(lines, index):
            rows = [split_table_row(lines[index])]
            index += 2
            while index < len(lines):
                candidate = strip_line(lines[index])
                if not candidate.startswith("|"):
                    break
                row = split_table_row(candidate)
                if len(row) != len(rows[0]):
                    raise ValueError(
                        f"Markdown 表格第 {index + 1} 行列数不一致："
                        f"期望 {len(rows[0])} 列，实际 {len(row)} 列"
                    )
                rows.append(row)
                index += 1
            blocks.append({"type": "table", "rows": rows})
            continue

        paragraph_lines = [line]
        index += 1
        while index < len(lines):
            candidate = strip_line(lines[index])
            if not candidate or is_block_start(lines, index):
                break
            paragraph_lines.append(candidate)
            index += 1
        blocks.append({"type": "paragraph", "text": " ".join(paragraph_lines)})

    for block_index, block in enumerate(blocks):
        if block["type"] != "image":
            continue
        if block_index + 1 < len(blocks):
            following = blocks[block_index + 1]
            if following["type"] == "figure_caption":
                block["caption"] = following["text"]
    return blocks


def normalize_image_source(source: str, markdown_path: Path) -> Path:
    value = source.strip()
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1].strip()

    title_match = re.match(r'^(.*?)\s+["\'].*["\']$', value)
    if title_match:
        value = title_match.group(1).strip()

    if value.lower().startswith("file:"):
        parsed = urlsplit(value)
        path_text = unquote(parsed.path)
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            path_text = f"//{parsed.netloc}{path_text}"
        if re.match(r"^/[A-Za-z]:[\\/]", path_text):
            path_text = path_text[1:]
        image_path = Path(path_text.replace("/", "\\"))
    else:
        image_path = Path(unquote(value))
        if not image_path.is_absolute():
            image_path = markdown_path.parent / image_path

    image_path = image_path.resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"Markdown 图片不存在：{image_path}")
    return image_path
