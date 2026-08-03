from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from lxml import etree

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.word_template_inserter.markdown import parse_generic_markdown


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"w": W, "r": R}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def read_parts(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in package.namelist()}


def parse_xml(parts: dict[str, bytes], name: str) -> etree._Element:
    return etree.fromstring(parts[name])


def find_control(root: etree._Element, tag: str) -> etree._Element:
    controls = root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=tag,
    )
    if len(controls) != 1:
        raise RuntimeError(f"Tag {tag!r} 期望 1 个，实际 {len(controls)} 个")
    return controls[0]


def paragraph_text(paragraph: etree._Element) -> str:
    return "".join(paragraph.xpath(".//w:t/text()", namespaces=NS))


def style_map(parts: dict[str, bytes]) -> dict[str, str]:
    root = parse_xml(parts, "word/styles.xml")
    result: dict[str, str] = {}
    for style in root.xpath("./w:style", namespaces=NS):
        style_id = style.get(qn("styleId"), "")
        name = style.find("w:name", namespaces=NS)
        result[style_id] = name.get(qn("val"), "") if name is not None else ""
    return result


def paragraph_style_name(
    paragraph: etree._Element, styles: dict[str, str]
) -> str:
    node = paragraph.find("w:pPr/w:pStyle", namespaces=NS)
    if node is None:
        return "Normal"
    return styles.get(node.get(qn("val"), ""), node.get(qn("val"), ""))


def table_rows(table: etree._Element) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.xpath("./w:tr", namespaces=NS):
        cells = []
        for cell in row.xpath("./w:tc", namespaces=NS):
            cells.append("".join(cell.xpath(".//w:t/text()", namespaces=NS)))
        rows.append(cells)
    return rows


def c14n(element: etree._Element) -> bytes:
    return etree.tostring(element, method="c14n", with_comments=True)


def tag_histogram(root: etree._Element) -> Counter[str]:
    return Counter(
        node.get(qn("val"), "")
        for node in root.xpath(".//w:sdtPr/w:tag", namespaces=NS)
    )


def relationship_set(parts: dict[str, bytes], name: str) -> set[tuple[str, ...]]:
    root = parse_xml(parts, name)
    return {
        (
            node.get("Id", ""),
            node.get("Type", ""),
            node.get("Target", ""),
            node.get("TargetMode", ""),
        )
        for node in root
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("markdown", type=Path)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()

    baseline_parts = read_parts(args.baseline)
    candidate_parts = read_parts(args.candidate)
    baseline_root = parse_xml(baseline_parts, "word/document.xml")
    candidate_root = parse_xml(candidate_parts, "word/document.xml")
    baseline_control = find_control(baseline_root, args.tag)
    candidate_control = find_control(candidate_root, args.tag)

    if tag_histogram(baseline_root) != tag_histogram(candidate_root):
        raise RuntimeError("内容控件 Tag 集合或数量发生变化")

    baseline_pr = baseline_control.find("w:sdtPr", namespaces=NS)
    candidate_pr = candidate_control.find("w:sdtPr", namespaces=NS)
    if baseline_pr is None or candidate_pr is None or c14n(baseline_pr) != c14n(candidate_pr):
        raise RuntimeError("目标内容控件的 SDT 属性外壳发生变化")

    baseline_content = baseline_control.find("w:sdtContent", namespaces=NS)
    candidate_content = candidate_control.find("w:sdtContent", namespaces=NS)
    if baseline_content is None or candidate_content is None:
        raise RuntimeError("目标内容控件缺少 sdtContent")

    blocks = parse_generic_markdown(args.markdown)
    actual = [
        child
        for child in candidate_content
        if child.tag in {qn("p"), qn("tbl")}
    ]
    if len(actual) != len(blocks):
        raise RuntimeError(
            f"内容块数量不一致：Markdown {len(blocks)}，DOCX {len(actual)}"
        )

    styles = style_map(candidate_parts)
    expected_counts = Counter(block["type"] for block in blocks)
    actual_counts: Counter[str] = Counter()
    for expected, element in zip(blocks, actual):
        block_type = expected["type"]
        actual_counts[block_type] += 1
        if block_type == "table":
            if element.tag != qn("tbl"):
                raise RuntimeError("Markdown 表格没有生成 Word 表格")
            if table_rows(element) != expected["rows"]:
                raise RuntimeError("Word 表格单元格文本与 Markdown 不一致")
            continue
        if element.tag != qn("p"):
            raise RuntimeError(f"{block_type} 没有生成 Word 段落")
        if block_type != "image" and paragraph_text(element) != expected["text"]:
            raise RuntimeError(f"{block_type} 文本与 Markdown 不一致")
        if block_type == "heading":
            expected_style = f"heading {expected['level']}"
        elif block_type == "table_caption":
            expected_style = "标题_表"
        elif block_type == "figure_caption":
            expected_style = "标题_图"
        else:
            expected_style = "normal"
        actual_style = paragraph_style_name(element, styles).lower()
        if actual_style != expected_style.lower():
            raise RuntimeError(
                f"{block_type} 样式不一致：期望 {expected_style}，实际 {actual_style}"
            )

    if candidate_content.xpath(".//w:drawing", namespaces=NS):
        raise RuntimeError("无图章节中出现了图片对象")

    baseline_content.clear()
    candidate_content.clear()
    if c14n(baseline_root) != c14n(candidate_root):
        raise RuntimeError("目标内容控件之外的 document.xml 结构发生变化")

    changed_parts = sorted(
        name
        for name in set(baseline_parts) | set(candidate_parts)
        if hashlib.sha256(baseline_parts.get(name, b"")).digest()
        != hashlib.sha256(candidate_parts.get(name, b"")).digest()
    )
    serialization_only_parts: list[str] = []
    relationship_part = "word/_rels/document.xml.rels"
    if relationship_part in changed_parts:
        if relationship_set(baseline_parts, relationship_part) != relationship_set(
            candidate_parts, relationship_part
        ):
            raise RuntimeError("document.xml.rels 的关系集合发生变化")
        serialization_only_parts.append(relationship_part)
    unexpected_parts = sorted(
        set(changed_parts)
        - {"word/document.xml", "word/numbering.xml"}
        - set(serialization_only_parts)
    )
    if unexpected_parts:
        raise RuntimeError(f"目标范围外包部件发生变化：{unexpected_parts}")

    report = {
        "tag": args.tag,
        "tag_count": 1,
        "content_control_preserved": True,
        "outside_target_unchanged": True,
        "blocks": len(blocks),
        "block_counts": dict(expected_counts),
        "tables": expected_counts["table"],
        "images": expected_counts["image"],
        "first_anchor": blocks[0]["text"],
        "last_anchor": blocks[-1]["text"],
        "changed_parts": changed_parts,
        "serialization_only_parts": serialization_only_parts,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
