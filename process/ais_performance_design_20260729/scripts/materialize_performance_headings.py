from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML = "http://www.w3.org/XML/1998/namespace"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def find_heading_style_id(styles_root: etree._Element, level: int) -> str:
    expected = f"heading {level}"
    matches = []
    for style in styles_root.findall(qn("style")):
        name = style.find(qn("name"))
        value = name.get(qn("val"), "") if name is not None else ""
        if value.lower() == expected:
            matches.append(style.get(qn("styleId"), ""))
    if len(matches) != 1:
        raise RuntimeError(
            f"Heading {level} 样式期望 1 个，实际 {len(matches)} 个"
        )
    return matches[0]


def ensure_numbering_disabled(paragraph: etree._Element) -> None:
    ppr = paragraph.find(qn("pPr"))
    if ppr is None:
        ppr = etree.Element(qn("pPr"))
        paragraph.insert(0, ppr)
    num_pr = ppr.find(qn("numPr"))
    if num_pr is None:
        num_pr = etree.Element(qn("numPr"))
        ppr.append(num_pr)
    ilvl = num_pr.find(qn("ilvl"))
    if ilvl is None:
        ilvl = etree.Element(qn("ilvl"))
        num_pr.insert(0, ilvl)
    ilvl.set(qn("val"), "2")
    num_id = num_pr.find(qn("numId"))
    if num_id is None:
        num_id = etree.Element(qn("numId"))
        num_pr.append(num_id)
    num_id.set(qn("val"), "0")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--parent-number", required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    args = parser.parse_args()

    if args.input_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("输入和输出 DOCX 路径必须不同")
    if args.output_docx.exists():
        raise FileExistsError(f"拒绝覆盖已有输出：{args.output_docx}")

    with zipfile.ZipFile(args.input_docx, "r") as source:
        infos = source.infolist()
        payloads = {info.filename: source.read(info.filename) for info in infos}

    document = etree.fromstring(payloads["word/document.xml"])
    styles = etree.fromstring(payloads["word/styles.xml"])
    heading_style_id = find_heading_style_id(styles, 3)
    controls = document.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=args.tag,
    )
    if len(controls) != 1:
        raise RuntimeError(
            f"Tag {args.tag!r} 期望 1 个，实际 {len(controls)} 个"
        )
    content = controls[0].find(qn("sdtContent"))
    if content is None:
        raise RuntimeError("目标内容控件缺少 sdtContent")

    headings = []
    for paragraph in content.findall(qn("p")):
        style = paragraph.find(qn("pPr") + "/" + qn("pStyle"))
        if style is not None and style.get(qn("val")) == heading_style_id:
            headings.append(paragraph)
    if len(headings) != args.expected_count:
        raise RuntimeError(
            f"Heading 3 期望 {args.expected_count} 个，实际 {len(headings)} 个"
        )

    materialized = []
    for index, paragraph in enumerate(headings, start=1):
        text_nodes = paragraph.xpath(".//w:t", namespaces=NS)
        if not text_nodes:
            raise RuntimeError("标题缺少文本节点")
        visible = "".join(node.text or "" for node in text_nodes)
        if re.match(r"^\d+(?:\.\d+)+\s+", visible):
            raise RuntimeError(f"标题已经物化编号：{visible!r}")
        ensure_numbering_disabled(paragraph)
        prefix = f"{args.parent_number}.{index}\u3000"
        text_nodes[0].text = prefix + (text_nodes[0].text or "")
        text_nodes[0].set(f"{{{XML}}}space", "preserve")
        materialized.append(f"{args.parent_number}.{index}")

    payloads["word/document.xml"] = etree.tostring(
        document,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )
    args.output_docx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output_docx, "w") as target:
        for info in infos:
            target.writestr(info, payloads[info.filename])

    print(
        {
            "tag": args.tag,
            "parent_number": args.parent_number,
            "materialized_headings": materialized,
        }
    )


if __name__ == "__main__":
    main()
