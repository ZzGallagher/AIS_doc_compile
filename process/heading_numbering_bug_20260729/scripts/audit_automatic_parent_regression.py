from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
MANUAL_NUMBER_RE = re.compile(r"^\s*\d+(?:\.\d+)+(?:\s|\u3000)+")


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def package_parts(path: Path) -> dict[str, bytes]:
    with ZipFile(path) as package:
        return {
            name: package.read(name)
            for name in package.namelist()
        }


def control(root, tag_value: str):
    matches = root.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=tag_value,
    )
    if len(matches) != 1:
        raise RuntimeError(
            f"Tag {tag_value!r} 期望 1 个，实际 {len(matches)} 个"
        )
    return matches[0]


def paragraph_text(paragraph) -> str:
    return "".join(paragraph.xpath(".//w:t/text()", namespaces=NS))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", default="automatic_numbering_test")
    args = parser.parse_args()

    source_parts = package_parts(args.source_docx)
    output_parts = package_parts(args.output_docx)
    source_root = etree.fromstring(source_parts["word/document.xml"])
    output_root = etree.fromstring(output_parts["word/document.xml"])
    styles = etree.fromstring(output_parts["word/styles.xml"])
    heading_style_ids = {}
    for level in range(3, 6):
        matches = [
            style
            for style in styles.findall(qn("style"))
            if (
                (name := style.find(qn("name"))) is not None
                and name.get(qn("val"), "").lower()
                == f"heading {level}"
            )
        ]
        if len(matches) != 1:
            raise RuntimeError(
                f"Heading {level} 样式期望 1 个，实际 {len(matches)} 个"
            )
        heading_style_ids[level] = matches[0].get(qn("styleId"))
    source_control = control(source_root, args.tag)
    output_control = control(output_root, args.tag)
    output_content = output_control.find(qn("sdtContent"))
    if output_content is None:
        raise RuntimeError("目标内容控件缺少 sdtContent")

    headings = []
    for paragraph in output_content.findall(qn("p")):
        style = paragraph.find(qn("pPr") + "/" + qn("pStyle"))
        style_id = style.get(qn("val")) if style is not None else None
        if style_id not in set(heading_style_ids.values()):
            continue
        text = paragraph_text(paragraph)
        if MANUAL_NUMBER_RE.match(text):
            raise RuntimeError(f"标题文本含手写章节号：{text!r}")
        num_pr = paragraph.find(qn("pPr") + "/" + qn("numPr"))
        num_id = (
            num_pr.find(qn("numId"))
            if num_pr is not None
            else None
        )
        level = (
            num_pr.find(qn("ilvl"))
            if num_pr is not None
            else None
        )
        if num_id is None or num_id.get(qn("val")) in {None, "0"}:
            raise RuntimeError(f"标题未绑定非零编号实例：{text!r}")
        if level is None:
            raise RuntimeError(f"标题缺少编号层级：{text!r}")
        headings.append(
            {
                "style_id": style_id,
                "text": text,
                "ilvl": level.get(qn("val")),
                "num_id": num_id.get(qn("val")),
            }
        )

    expected = [
        (heading_style_ids[3], "自动编号三级标题一", "2"),
        (heading_style_ids[4], "自动编号四级标题", "3"),
        (heading_style_ids[5], "自动编号五级标题", "4"),
        (heading_style_ids[3], "自动编号三级标题二", "2"),
    ]
    actual = [
        (item["style_id"], item["text"], item["ilvl"])
        for item in headings
    ]
    if actual != expected:
        raise RuntimeError(f"标题结构不符合预期：{actual!r}")
    num_ids = {item["num_id"] for item in headings}
    if len(num_ids) != 1:
        raise RuntimeError(f"标题没有共用同一编号实例：{sorted(num_ids)}")
    scoped_num_id = next(iter(num_ids))

    numbering = etree.fromstring(output_parts["word/numbering.xml"])
    nums = [
        item
        for item in numbering.findall(qn("num"))
        if item.get(qn("numId")) == scoped_num_id
    ]
    if len(nums) != 1:
        raise RuntimeError("局部编号实例不唯一")
    abstract_id = nums[0].find(qn("abstractNumId")).get(qn("val"))
    abstracts = [
        item
        for item in numbering.findall(qn("abstractNum"))
        if item.get(qn("abstractNumId")) == abstract_id
    ]
    if len(abstracts) != 1:
        raise RuntimeError("局部编号定义不唯一")
    abstract = abstracts[0]
    name = abstract.find(qn("name"))
    if (
        name is None
        or not name.get(qn("val"), "").startswith(
            "word_template_inserter.scoped:4.4:3-5:"
        )
    ):
        raise RuntimeError("局部编号定义没有绑定父编号 4.4")
    if abstract.xpath(".//w:pStyle", namespaces=NS):
        raise RuntimeError("局部编号定义仍反向绑定标题样式")
    identities = [
        abstract.find(qn(tag)).get(qn("val"))
        for tag in ("nsid", "tmpl")
    ]
    if len(set(value.upper() for value in identities)) != 2:
        raise RuntimeError("局部编号的 nsid 与 tmpl 不唯一")
    level_texts = {
        level.get(qn("ilvl")): level.find(qn("lvlText")).get(qn("val"))
        for level in abstract.findall(qn("lvl"))
        if level.get(qn("ilvl")) in {"2", "3", "4"}
    }
    if level_texts != {
        "2": "4.4.%3\u3000",
        "3": "4.4.%3.%4\u3000",
        "4": "4.4.%3.%4.%5\u3000",
    }:
        raise RuntimeError(f"局部编号格式错误：{level_texts!r}")

    source_content = source_control.find(qn("sdtContent"))
    if source_content is None:
        raise RuntimeError("源内容控件缺少 sdtContent")
    source_content.clear()
    output_content.clear()
    if etree.tostring(source_root, method="c14n") != etree.tostring(
        output_root,
        method="c14n",
    ):
        raise RuntimeError("目标内容控件之外的 document.xml 发生变化")

    changed_parts = sorted(
        name
        for name in set(source_parts) | set(output_parts)
        if hashlib.sha256(source_parts.get(name, b"")).digest()
        != hashlib.sha256(output_parts.get(name, b"")).digest()
    )
    if changed_parts != ["word/document.xml", "word/numbering.xml"]:
        raise RuntimeError(f"Word 包变更范围异常：{changed_parts}")

    print(
        json.dumps(
            {
                "tag": args.tag,
                "parent_number": "4.4",
                "headings": headings,
                "scoped_num_id": scoped_num_id,
                "level_texts": level_texts,
                "changed_parts": changed_parts,
                "manual_numbers_absent": True,
                "outside_target_unchanged": True,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
