from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--parent-number", required=True)
    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(f"拒绝覆盖已有输出：{args.output}")

    with zipfile.ZipFile(args.input) as package:
        document = etree.fromstring(package.read("word/document.xml"))
        numbering = etree.fromstring(package.read("word/numbering.xml"))
        controls = document.xpath(
            ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
            namespaces=NS,
            tag=args.tag,
        )
        if len(controls) != 1:
            raise RuntimeError(
                f"Tag {args.tag!r} 期望 1 个，实际 {len(controls)} 个"
            )
        number_ids = {
            value
            for value in controls[0].xpath(
                "./w:sdtContent/w:p/w:pPr/w:numPr/w:numId/@w:val",
                namespaces=NS,
            )
        }
        if len(number_ids) != 1:
            raise RuntimeError(f"目标标题应共用一个 numId，实际为 {number_ids}")
        number_id = next(iter(number_ids))
        abstract_values = numbering.xpath(
            "./w:num[@w:numId=$number_id]/w:abstractNumId/@w:val",
            namespaces=NS,
            number_id=number_id,
        )
        if len(abstract_values) != 1:
            raise RuntimeError(f"numId {number_id} 无法唯一定位 abstractNum")
        abstract_id = abstract_values[0]
        abstracts = numbering.xpath(
            "./w:abstractNum[@w:abstractNumId=$abstract_id]",
            namespaces=NS,
            abstract_id=abstract_id,
        )
        if len(abstracts) != 1:
            raise RuntimeError(f"abstractNumId {abstract_id} 无法唯一定位")
        abstract = abstracts[0]
        expected_prefix = (
            f"word_template_inserter.scoped:{args.parent_number}:"
        )
        names = abstract.xpath("./w:name/@w:val", namespaces=NS)
        if len(names) != 1 or not names[0].startswith(expected_prefix):
            raise RuntimeError(
                f"目标编号定义不是 {args.parent_number} 的作用域编号：{names}"
            )

        removed = 0
        for style_link in abstract.xpath("./w:lvl/w:pStyle", namespaces=NS):
            style_link.getparent().remove(style_link)
            removed += 1

        used_identities = {
            value
            for other in numbering.xpath("./w:abstractNum", namespaces=NS)
            if other is not abstract
            for value in other.xpath(
                "./w:nsid/@w:val | ./w:tmpl/@w:val", namespaces=NS
            )
        }

        def unique_identity(label: str) -> str:
            counter = 0
            while True:
                seed = (
                    f"{args.tag}:{args.parent_number}:{number_id}:"
                    f"{label}:{counter}"
                )
                value = hashlib.sha256(seed.encode("utf-8")).hexdigest()[
                    :8
                ].upper()
                if value not in used_identities:
                    used_identities.add(value)
                    return value
                counter += 1

        nsid = abstract.find("w:nsid", namespaces=NS)
        tmpl = abstract.find("w:tmpl", namespaces=NS)
        if nsid is None or tmpl is None:
            raise RuntimeError("作用域编号缺少 nsid 或 tmpl")
        nsid.set(qn("val"), unique_identity("nsid"))
        tmpl.set(qn("val"), unique_identity("tmpl"))

        replacement = etree.tostring(
            numbering,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=True,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, "w") as output:
            for info in package.infolist():
                data = (
                    replacement
                    if info.filename == "word/numbering.xml"
                    else package.read(info.filename)
                )
                output.writestr(info, data)


if __name__ == "__main__":
    main()
