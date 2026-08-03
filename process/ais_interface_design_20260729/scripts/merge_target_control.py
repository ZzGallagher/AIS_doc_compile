from __future__ import annotations

import argparse
import copy
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def find_control(root: etree._Element, tag: str) -> etree._Element:
    controls = root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=tag,
    )
    if len(controls) != 1:
        raise RuntimeError(f"Tag {tag!r} 期望 1 个，实际 {len(controls)} 个")
    return controls[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("rendered_candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(f"拒绝覆盖已有输出：{args.output}")

    with zipfile.ZipFile(args.baseline) as baseline_package:
        baseline_document = etree.fromstring(
            baseline_package.read("word/document.xml")
        )
        with zipfile.ZipFile(args.rendered_candidate) as candidate_package:
            candidate_document = etree.fromstring(
                candidate_package.read("word/document.xml")
            )
            baseline_control = find_control(baseline_document, args.tag)
            candidate_control = find_control(candidate_document, args.tag)
            baseline_content = baseline_control.find("w:sdtContent", namespaces=NS)
            candidate_content = candidate_control.find("w:sdtContent", namespaces=NS)
            if baseline_content is None or candidate_content is None:
                raise RuntimeError("目标内容控件缺少 sdtContent")

            for child in list(baseline_content):
                baseline_content.remove(child)
            for child in candidate_content:
                baseline_content.append(copy.deepcopy(child))

            replacement_parts = {
                "word/document.xml": etree.tostring(
                    baseline_document,
                    xml_declaration=True,
                    encoding="UTF-8",
                    standalone=True,
                ),
                "word/numbering.xml": candidate_package.read(
                    "word/numbering.xml"
                ),
            }

        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, "w") as output_package:
            for info in baseline_package.infolist():
                data = replacement_parts.get(info.filename)
                if data is None:
                    data = baseline_package.read(info.filename)
                output_package.writestr(info, data)


if __name__ == "__main__":
    main()
