from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def read_package(path: Path) -> tuple[list[zipfile.ZipInfo], dict[str, bytes]]:
    with zipfile.ZipFile(path, "r") as package:
        infos = package.infolist()
        return infos, {info.filename: package.read(info.filename) for info in infos}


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
            f"Expected one {expected!r} style, found {len(matches)}"
        )
    return matches[0]


def find_control(document_root: etree._Element, tag: str) -> etree._Element:
    matches = document_root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=tag,
    )
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one content control tagged {tag!r}, found {len(matches)}"
        )
    return matches[0]


def materialize_headings(
    document_xml: bytes,
    styles_xml: bytes,
    *,
    tag: str,
    parent_number: str,
) -> tuple[bytes, str, int]:
    document_root = etree.fromstring(document_xml)
    styles_root = etree.fromstring(styles_xml)
    heading_style_id = find_heading_style_id(styles_root, 3)
    control = find_control(document_root, tag)
    content = control.find(qn("sdtContent"))
    if content is None:
        raise RuntimeError("Target content control has no sdtContent")

    headings = []
    for paragraph in content.findall(qn("p")):
        style = paragraph.find(qn("pPr") + "/" + qn("pStyle"))
        if style is not None and style.get(qn("val")) == heading_style_id:
            headings.append(paragraph)
    if len(headings) != 8:
        raise RuntimeError(f"Expected 8 Heading 3 paragraphs, found {len(headings)}")

    scoped_num_ids = set()
    for index, paragraph in enumerate(headings, start=1):
        text_nodes = paragraph.xpath(".//w:t", namespaces=NS)
        if not text_nodes:
            raise RuntimeError("Heading has no text node")
        visible_text = "".join(node.text or "" for node in text_nodes)
        if re.match(r"^\d+(?:\.\d+)+\s+", visible_text):
            raise RuntimeError(f"Heading is already materialized: {visible_text!r}")

        ppr = paragraph.find(qn("pPr"))
        num_pr = ppr.find(qn("numPr")) if ppr is not None else None
        num_id = num_pr.find(qn("numId")) if num_pr is not None else None
        if num_id is None:
            raise RuntimeError("Heading has no direct numId")
        scoped_num_ids.add(num_id.get(qn("val"), ""))
        num_id.set(qn("val"), "0")

        text_nodes[0].text = (
            f"{parent_number}.{index}\u3000" + (text_nodes[0].text or "")
        )
        text_nodes[0].set(
            "{http://www.w3.org/XML/1998/namespace}space",
            "preserve",
        )

    if len(scoped_num_ids) != 1 or "" in scoped_num_ids:
        raise RuntimeError(f"Unexpected scoped numIds: {sorted(scoped_num_ids)}")
    return (
        etree.tostring(
            document_root,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=True,
        ),
        next(iter(scoped_num_ids)),
        len(headings),
    )


def drop_scoped_numbering(
    numbering_xml: bytes,
    *,
    num_id: str,
    parent_number: str,
) -> bytes:
    root = etree.fromstring(numbering_xml)
    matching_nums = [
        node
        for node in root.findall(qn("num"))
        if node.get(qn("numId")) == num_id
    ]
    if len(matching_nums) != 1:
        raise RuntimeError(
            f"Expected one numbering instance {num_id}, found {len(matching_nums)}"
        )
    abstract_ref = matching_nums[0].find(qn("abstractNumId"))
    if abstract_ref is None:
        raise RuntimeError("Scoped numbering instance has no abstractNumId")
    abstract_id = abstract_ref.get(qn("val"), "")
    matching_abstracts = [
        node
        for node in root.findall(qn("abstractNum"))
        if node.get(qn("abstractNumId")) == abstract_id
    ]
    if len(matching_abstracts) != 1:
        raise RuntimeError(
            f"Expected one abstract numbering definition {abstract_id}, "
            f"found {len(matching_abstracts)}"
        )
    name = matching_abstracts[0].find(qn("name"))
    marker = name.get(qn("val"), "") if name is not None else ""
    expected_prefix = (
        f"word_template_inserter.scoped:{parent_number}:3-5:"
    )
    if not marker.startswith(expected_prefix):
        raise RuntimeError(
            f"Numbering instance {num_id} is not the expected scope: {marker!r}"
        )
    root.remove(matching_nums[0])
    root.remove(matching_abstracts[0])
    return etree.tostring(
        root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--parent-number", required=True)
    args = parser.parse_args()

    if args.input_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("Input and output DOCX paths must differ")
    if args.output_docx.exists():
        raise FileExistsError(args.output_docx)

    infos, payloads = read_package(args.input_docx)
    document_name = "word/document.xml"
    numbering_name = "word/numbering.xml"
    styles_name = "word/styles.xml"
    payloads[document_name], num_id, count = materialize_headings(
        payloads[document_name],
        payloads[styles_name],
        tag=args.tag,
        parent_number=args.parent_number,
    )
    payloads[numbering_name] = drop_scoped_numbering(
        payloads[numbering_name],
        num_id=num_id,
        parent_number=args.parent_number,
    )

    args.output_docx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output_docx, "w") as package:
        for info in infos:
            package.writestr(info, payloads[info.filename])
    print(
        {
            "tag": args.tag,
            "parent_number": args.parent_number,
            "materialized_headings": count,
            "removed_scoped_num_id": num_id,
        }
    )


if __name__ == "__main__":
    main()
