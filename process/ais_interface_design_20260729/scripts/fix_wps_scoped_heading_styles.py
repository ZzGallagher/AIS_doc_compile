from __future__ import annotations

import argparse
import copy
import re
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
        styles = etree.fromstring(package.read("word/styles.xml"))
        controls = document.xpath(
            ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
            namespaces=NS,
            tag=args.tag,
        )
        if len(controls) != 1:
            raise RuntimeError(
                f"Tag {args.tag!r} 期望 1 个，实际 {len(controls)} 个"
            )
        heading_paragraphs = controls[0].xpath(
            "./w:sdtContent/w:p[w:pPr/w:numPr]",
            namespaces=NS,
        )
        if not heading_paragraphs:
            raise RuntimeError("目标内容控件中未发现带编号的标题")

        number_ids = {
            value
            for paragraph in heading_paragraphs
            for value in paragraph.xpath(
                "./w:pPr/w:numPr/w:numId/@w:val", namespaces=NS
            )
        }
        if len(number_ids) != 1:
            raise RuntimeError(f"目标标题应共用一个 numId，实际为 {number_ids}")
        number_id = next(iter(number_ids))

        style_ids_by_level: dict[int, str] = {}
        for paragraph in heading_paragraphs:
            levels = paragraph.xpath(
                "./w:pPr/w:numPr/w:ilvl/@w:val", namespaces=NS
            )
            style_ids = paragraph.xpath(
                "./w:pPr/w:pStyle/@w:val", namespaces=NS
            )
            if len(levels) != 1 or len(style_ids) != 1:
                raise RuntimeError("目标标题缺少唯一的层级或段落样式")
            level = int(levels[0]) + 1
            style_ids_by_level.setdefault(level, style_ids[0])
            if style_ids_by_level[level] != style_ids[0]:
                raise RuntimeError(f"Heading {level} 使用了多个段落样式")

        scoped_style_ids: dict[int, str] = {}
        for level, source_style_id in sorted(style_ids_by_level.items()):
            source_styles = styles.xpath(
                "./w:style[@w:styleId=$style_id]",
                namespaces=NS,
                style_id=source_style_id,
            )
            if len(source_styles) != 1:
                raise RuntimeError(f"段落样式 {source_style_id} 无法唯一定位")
            token = re.sub(r"[^A-Za-z0-9]+", "_", args.parent_number)
            scoped_style_id = f"InterfaceHeading{level}_{token}"
            if styles.xpath(
                "./w:style[@w:styleId=$style_id]",
                namespaces=NS,
                style_id=scoped_style_id,
            ):
                raise RuntimeError(f"作用域样式已存在：{scoped_style_id}")
            scoped_style = copy.deepcopy(source_styles[0])
            scoped_style.set(qn("styleId"), scoped_style_id)
            name = scoped_style.find("w:name", namespaces=NS)
            if name is None:
                name = etree.Element(qn("name"))
                scoped_style.insert(0, name)
            name.set(qn("val"), f"Interface Heading {level} {args.parent_number}")
            auto_redefine = scoped_style.find("w:autoRedefine", namespaces=NS)
            if auto_redefine is not None:
                scoped_style.remove(auto_redefine)
            num_id = scoped_style.find(
                "w:pPr/w:numPr/w:numId", namespaces=NS
            )
            ilvl = scoped_style.find(
                "w:pPr/w:numPr/w:ilvl", namespaces=NS
            )
            if num_id is None or ilvl is None:
                raise RuntimeError(f"源 Heading {level} 样式缺少编号属性")
            num_id.set(qn("val"), number_id)
            ilvl.set(qn("val"), str(level - 1))
            styles.append(scoped_style)
            scoped_style_ids[level] = scoped_style_id

        for paragraph in heading_paragraphs:
            level = int(
                paragraph.xpath(
                    "./w:pPr/w:numPr/w:ilvl/@w:val", namespaces=NS
                )[0]
            ) + 1
            paragraph.xpath(
                "./w:pPr/w:pStyle", namespaces=NS
            )[0].set(qn("val"), scoped_style_ids[level])

        replacements = {
            "word/document.xml": etree.tostring(
                document,
                xml_declaration=True,
                encoding="UTF-8",
                standalone=True,
            ),
            "word/styles.xml": etree.tostring(
                styles,
                xml_declaration=True,
                encoding="UTF-8",
                standalone=True,
            ),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, "w") as output:
            for info in package.infolist():
                data = replacements.get(info.filename, package.read(info.filename))
                output.writestr(info, data)


if __name__ == "__main__":
    main()
