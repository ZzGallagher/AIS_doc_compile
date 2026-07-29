from __future__ import annotations

import argparse
import hashlib
import json
import re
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
NS = {"w": W}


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
    for style in root.findall(qn("style")):
        style_id = style.get(qn("styleId"), "")
        name = style.find(qn("name"))
        result[style_id] = name.get(qn("val"), "") if name is not None else ""
    return result


def paragraph_style_name(
    paragraph: etree._Element, styles: dict[str, str]
) -> str:
    node = paragraph.find(qn("pPr") + "/" + qn("pStyle"))
    if node is None:
        return "Normal"
    return styles.get(node.get(qn("val"), ""), node.get(qn("val"), ""))


def table_rows(table: etree._Element) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.xpath("./w:tr", namespaces=NS):
        rows.append(
            [
                "".join(cell.xpath(".//w:t/text()", namespaces=NS))
                for cell in row.xpath("./w:tc", namespaces=NS)
            ]
        )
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
    parser.add_argument("--parent-number", required=True)
    args = parser.parse_args()

    baseline_parts = read_parts(args.baseline)
    candidate_parts = read_parts(args.candidate)
    baseline_root = parse_xml(baseline_parts, "word/document.xml")
    candidate_root = parse_xml(candidate_parts, "word/document.xml")
    baseline_control = find_control(baseline_root, args.tag)
    candidate_control = find_control(candidate_root, args.tag)

    if tag_histogram(baseline_root) != tag_histogram(candidate_root):
        raise RuntimeError("内容控件 Tag 集合或数量发生变化")
    baseline_pr = baseline_control.find(qn("sdtPr"))
    candidate_pr = candidate_control.find(qn("sdtPr"))
    if (
        baseline_pr is None
        or candidate_pr is None
        or c14n(baseline_pr) != c14n(candidate_pr)
    ):
        raise RuntimeError("目标内容控件的 SDT 属性外壳发生变化")

    content = candidate_control.find(qn("sdtContent"))
    if content is None:
        raise RuntimeError("目标内容控件缺少 sdtContent")
    blocks = parse_generic_markdown(args.markdown)
    actual = [
        child for child in content if child.tag in {qn("p"), qn("tbl")}
    ]
    if len(actual) != len(blocks):
        raise RuntimeError(
            f"内容块数量不一致：Markdown {len(blocks)}，DOCX {len(actual)}"
        )

    styles = style_map(candidate_parts)
    counts: Counter[str] = Counter()
    heading_index = 0
    for expected, element in zip(blocks, actual):
        block_type = expected["type"]
        counts[block_type] += 1
        if block_type == "table":
            if element.tag != qn("tbl"):
                raise RuntimeError("Markdown 表格没有生成 Word 表格")
            if table_rows(element) != expected["rows"]:
                raise RuntimeError("Word 表格单元格文本与 Markdown 不一致")
            first_row = element.find(qn("tr"))
            header = (
                first_row.find(qn("trPr") + "/" + qn("tblHeader"))
                if first_row is not None
                else None
            )
            if header is None or header.get(qn("val"), "1") not in {"1", "true", "on"}:
                raise RuntimeError("Word 表格未设置重复表头")
            for row in element.findall(qn("tr")):
                cant_split = row.find(qn("trPr") + "/" + qn("cantSplit"))
                if (
                    cant_split is None
                    or cant_split.get(qn("val"), "1") not in {"1", "true", "on"}
                ):
                    raise RuntimeError("Word 表格存在允许跨页拆分的行")
            continue
        if element.tag != qn("p"):
            raise RuntimeError(f"{block_type} 没有生成 Word 段落")

        actual_text = paragraph_text(element)
        if block_type == "heading":
            heading_index += 1
            expected_text = (
                f"{args.parent_number}.{heading_index}\u3000{expected['text']}"
            )
            if actual_text != expected_text:
                raise RuntimeError(
                    f"标题文本不一致：{actual_text!r} != {expected_text!r}"
                )
            if paragraph_style_name(element, styles).lower() != "heading 3":
                raise RuntimeError("物化编号标题未使用 Heading 3")
            num_id = element.find(
                qn("pPr") + "/" + qn("numPr") + "/" + qn("numId")
            )
            ilvl = element.find(
                qn("pPr") + "/" + qn("numPr") + "/" + qn("ilvl")
            )
            if num_id is None or num_id.get(qn("val")) != "0":
                raise RuntimeError("物化编号标题的自动编号未禁用")
            if ilvl is None or ilvl.get(qn("val")) != "2":
                raise RuntimeError("物化编号标题的层级不是 Heading 3")
        else:
            if actual_text != expected["text"]:
                raise RuntimeError(f"{block_type} 文本与 Markdown 不一致")
            expected_style = (
                "标题_表" if block_type == "table_caption" else "normal"
            )
            if paragraph_style_name(element, styles).lower() != expected_style.lower():
                raise RuntimeError(
                    f"{block_type} 样式不一致：期望 {expected_style}，"
                    f"实际 {paragraph_style_name(element, styles)}"
                )

    if heading_index != 8:
        raise RuntimeError(f"Heading 3 期望 8 个，实际 {heading_index} 个")
    if candidate_control.xpath(".//w:drawing", namespaces=NS):
        raise RuntimeError("无图章节中出现图片对象")
    visible = "".join(candidate_control.xpath(".//w:t/text()", namespaces=NS))
    if "单击此处输入文字" in visible:
        raise RuntimeError("目标内容控件中仍有占位文字")
    if re.search(r"\b(?:REQ|PER|SW-CMP)-\d{3}\b", visible):
        raise RuntimeError("正式正文泄露内部追踪编号")

    baseline_content = baseline_control.find(qn("sdtContent"))
    if baseline_content is None:
        raise RuntimeError("基线目标内容控件缺少 sdtContent")
    baseline_content.clear()
    content.clear()
    if c14n(baseline_root) != c14n(candidate_root):
        raise RuntimeError("目标内容控件之外的 document.xml 结构发生变化")

    changed_parts = sorted(
        name
        for name in set(baseline_parts) | set(candidate_parts)
        if hashlib.sha256(baseline_parts.get(name, b"")).digest()
        != hashlib.sha256(candidate_parts.get(name, b"")).digest()
    )
    serialization_only_parts: list[str] = []
    rels_name = "word/_rels/document.xml.rels"
    if rels_name in changed_parts:
        if relationship_set(baseline_parts, rels_name) != relationship_set(
            candidate_parts, rels_name
        ):
            raise RuntimeError("document.xml.rels 的关系集合发生变化")
        serialization_only_parts.append(rels_name)
    unexpected = sorted(
        set(changed_parts)
        - {"word/document.xml"}
        - set(serialization_only_parts)
    )
    if unexpected:
        raise RuntimeError(f"目标范围外包部件发生变化：{unexpected}")

    report = {
        "tag": args.tag,
        "tag_count": 1,
        "content_control_preserved": True,
        "outside_target_unchanged": True,
        "blocks": len(blocks),
        "block_counts": dict(counts),
        "materialized_heading_numbers": [
            f"{args.parent_number}.{index}" for index in range(1, 9)
        ],
        "tables": counts["table"],
        "images": counts["image"],
        "placeholder_removed": True,
        "trace_ids_absent": True,
        "first_anchor": blocks[0]["text"],
        "last_anchor": blocks[-1]["text"],
        "changed_parts": changed_parts,
        "serialization_only_parts": serialization_only_parts,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
