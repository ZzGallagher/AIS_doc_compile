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


def c14n(element: etree._Element) -> bytes:
    return etree.tostring(element, method="c14n", with_comments=True)


def normalized_sdt_pr(control: etree._Element) -> bytes:
    pr = control.find(qn("sdtPr"))
    if pr is None:
        raise RuntimeError("content control has no sdtPr")
    clone = etree.fromstring(etree.tostring(pr))
    for node in clone.findall(qn("showingPlcHdr")):
        clone.remove(node)
    return c14n(clone)


def normalized_root(root: etree._Element) -> bytes:
    clone = etree.fromstring(etree.tostring(root))
    for node in clone.findall(".//" + qn("showingPlcHdr")):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)
    return c14n(clone)


def paragraph_text(paragraph: etree._Element) -> str:
    return "".join(paragraph.xpath(".//w:t/text()", namespaces=NS))


def table_rows(table: etree._Element) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.findall(qn("tr")):
        cells = []
        for cell in row.findall(qn("tc")):
            cells.append("".join(cell.xpath(".//w:t/text()", namespaces=NS)))
        rows.append(cells)
    return rows


def style_map(parts: dict[str, bytes]) -> dict[str, str]:
    root = parse_xml(parts, "word/styles.xml")
    result = {}
    for style in root.findall(qn("style")):
        style_id = style.get(qn("styleId"), "")
        name = style.find(qn("name"))
        result[style_id] = name.get(qn("val"), "") if name is not None else ""
    return result


def paragraph_style_name(paragraph: etree._Element, styles: dict[str, str]) -> str:
    node = paragraph.find(qn("pPr") + "/" + qn("pStyle"))
    if node is None:
        return "Normal"
    return styles.get(node.get(qn("val"), ""), node.get(qn("val"), ""))


def find_control(root: etree._Element, tag: str) -> etree._Element:
    controls = root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=tag,
    )
    if len(controls) != 1:
        raise RuntimeError(f"Tag {tag!r}: expected 1, found {len(controls)}")
    return controls[0]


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
        raise RuntimeError("content-control tag set or count changed")
    if normalized_sdt_pr(baseline_control) != normalized_sdt_pr(candidate_control):
        raise RuntimeError("target SDT properties changed")

    blocks = parse_generic_markdown(args.markdown)
    content = candidate_control.find(qn("sdtContent"))
    if content is None:
        raise RuntimeError("target SDT has no content")
    actual = [
        child
        for child in content
        if child.tag in {qn("p"), qn("tbl")}
    ]
    if len(actual) != len(blocks):
        raise RuntimeError(f"block count differs: {len(actual)} != {len(blocks)}")

    styles = style_map(candidate_parts)
    counts: Counter[str] = Counter()
    heading_numbers: list[str] = []
    for block, element in zip(blocks, actual):
        block_type = block["type"]
        counts[block_type] += 1
        if block_type == "table":
            if element.tag != qn("tbl"):
                raise RuntimeError("Markdown table did not become a Word table")
            if table_rows(element) != block["rows"]:
                raise RuntimeError("table cell text differs from Markdown")
            continue
        if element.tag != qn("p"):
            raise RuntimeError(f"{block_type} did not become a paragraph")
        actual_text = paragraph_text(element)
        if actual_text != block["text"]:
            raise RuntimeError(f"text differs: {actual_text!r} != {block['text']!r}")
        style = paragraph_style_name(element, styles).lower()
        if block_type == "heading":
            expected_style = f"heading {block['level']}"
            if style != expected_style:
                raise RuntimeError(f"heading style differs: {style!r}")
            num_id = element.find(qn("pPr") + "/" + qn("numPr") + "/" + qn("numId"))
            if num_id is None or num_id.get(qn("val")) == "0":
                raise RuntimeError("heading lacks active scoped numbering")
            heading_numbers.append(f"{args.parent_number}.{len(heading_numbers) + 1}")
        elif block_type == "paragraph" and style != "normal":
            raise RuntimeError(f"paragraph style differs: {style!r}")

    visible = "".join(candidate_control.xpath(".//w:t/text()", namespaces=NS))
    if "单击此处输入文字" in visible:
        raise RuntimeError("placeholder text remains")
    if re.search(r"\b(?:REQ|PER|SW-CMP)-\d{3}\b", visible):
        raise RuntimeError("internal traceability identifier leaked")

    baseline_content = baseline_control.find(qn("sdtContent"))
    baseline_content.clear()
    content.clear()
    if normalized_root(baseline_root) != normalized_root(candidate_root):
        raise RuntimeError("document.xml changed outside the target content control")

    changed_parts = sorted(
        name
        for name in set(baseline_parts) | set(candidate_parts)
        if hashlib.sha256(baseline_parts.get(name, b"")).digest()
        != hashlib.sha256(candidate_parts.get(name, b"")).digest()
    )
    allowed = {"word/document.xml", "word/numbering.xml"}
    rels_name = "word/_rels/document.xml.rels"
    if rels_name in changed_parts:
        if relationship_set(baseline_parts, rels_name) != relationship_set(
            candidate_parts,
            rels_name,
        ):
            raise RuntimeError("document relationship set changed")
        allowed.add(rels_name)
    unexpected = sorted(set(changed_parts) - allowed)
    if unexpected:
        raise RuntimeError(f"unexpected package-part changes: {unexpected}")

    print(
        json.dumps(
            {
                "tag": args.tag,
                "content_control_preserved": True,
                "outside_target_unchanged_vs_prepared_input": True,
                "blocks": len(blocks),
                "block_counts": dict(counts),
                "heading_numbers_expected": heading_numbers,
                "placeholder_removed": True,
                "changed_parts": changed_parts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
