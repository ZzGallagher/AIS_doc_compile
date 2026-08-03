from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def paragraph_text(paragraph: etree._Element) -> str:
    return "".join(paragraph.xpath(".//w:t/text()", namespaces=NS))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--expected-prefix", required=True)
    parser.add_argument("--parent-number", required=True)
    args = parser.parse_args()

    if args.input_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("input and output DOCX paths must differ")
    if args.output_docx.exists():
        raise FileExistsError(args.output_docx)

    with zipfile.ZipFile(args.input_docx, "r") as package:
        infos = package.infolist()
        payloads = {info.filename: package.read(info.filename) for info in infos}

    root = etree.fromstring(payloads["word/document.xml"])
    controls = root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=args.tag,
    )
    if len(controls) != 1:
        raise RuntimeError(f"expected one content control, found {len(controls)}")
    previous = controls[0].getprevious()
    while previous is not None and previous.tag != qn("p"):
        previous = previous.getprevious()
    if previous is None:
        raise RuntimeError("target content control has no preceding paragraph")

    visible = paragraph_text(previous)
    if not visible.startswith(args.expected_prefix):
        raise RuntimeError(
            f"unexpected parent heading text: {visible!r}; "
            f"expected prefix {args.expected_prefix!r}"
        )

    ppr = previous.find(qn("pPr"))
    if ppr is None:
        ppr = etree.Element(qn("pPr"))
        previous.insert(0, ppr)
    num_pr = ppr.find(qn("numPr"))
    if num_pr is None:
        num_pr = etree.SubElement(ppr, qn("numPr"))
    num_id = num_pr.find(qn("numId"))
    if num_id is None:
        num_id = etree.SubElement(num_pr, qn("numId"))
    num_id.set(qn("val"), "0")

    text_nodes = previous.xpath(".//w:t", namespaces=NS)
    if not text_nodes:
        raise RuntimeError("parent heading has no text node")
    if not visible.startswith(args.parent_number):
        text_nodes[0].text = f"{args.parent_number}\u3000" + (
            text_nodes[0].text or ""
        )
        text_nodes[0].set(
            "{http://www.w3.org/XML/1998/namespace}space",
            "preserve",
        )

    payloads["word/document.xml"] = etree.tostring(
        root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )

    args.output_docx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output_docx, "w") as package:
        for info in infos:
            package.writestr(info, payloads[info.filename])
    print(
        {
            "tag": args.tag,
            "parent_heading_before": visible,
            "parent_number": args.parent_number,
            "numId": "0",
        }
    )


if __name__ == "__main__":
    main()
