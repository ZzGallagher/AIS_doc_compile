from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def patch_numbering(numbering_xml: bytes, parent_number: str) -> tuple[bytes, dict]:
    root = etree.fromstring(numbering_xml)
    prefix = (
        f"word_template_inserter.scoped:{parent_number}:3-5:"
    )
    matches = []
    for abstract in root.findall(qn("abstractNum")):
        name = abstract.find(qn("name"))
        value = name.get(qn("val"), "") if name is not None else ""
        if value.startswith(prefix):
            matches.append((abstract, value))
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one scoped numbering definition for {parent_number}, "
            f"found {len(matches)}"
        )

    abstract, marker = matches[0]
    removed = 0
    level_texts = {}
    for level in abstract.findall(qn("lvl")):
        level_index = level.get(qn("ilvl"), "")
        style = level.find(qn("pStyle"))
        if style is not None:
            level.remove(style)
            removed += 1
        level_text = level.find(qn("lvlText"))
        if level_text is not None:
            level_texts[level_index] = level_text.get(qn("val"), "")

    expected = {
        "2": f"{parent_number}.%3\u3000",
        "3": f"{parent_number}.%3.%4\u3000",
        "4": f"{parent_number}.%3.%4.%5\u3000",
    }
    for level_index, expected_text in expected.items():
        if level_texts.get(level_index) != expected_text:
            raise RuntimeError(
                f"Scoped numbering level {level_index} is {level_texts.get(level_index)!r}, "
                f"expected {expected_text!r}"
            )
    if removed == 0:
        raise RuntimeError("Scoped numbering definition had no style links to remove")

    return (
        etree.tostring(
            root,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=True,
        ),
        {
            "marker": marker,
            "removed_style_links": removed,
            "level_texts": {
                key: level_texts[key] for key in ("2", "3", "4")
            },
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--parent-number", required=True)
    args = parser.parse_args()

    if args.input_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("Input and output DOCX paths must differ")
    if args.output_docx.exists():
        raise FileExistsError(args.output_docx)

    with zipfile.ZipFile(args.input_docx, "r") as source:
        infos = source.infolist()
        payloads = {info.filename: source.read(info.filename) for info in infos}
    name = "word/numbering.xml"
    if name not in payloads:
        raise RuntimeError("DOCX has no word/numbering.xml")

    payloads[name], report = patch_numbering(
        payloads[name],
        args.parent_number,
    )
    args.output_docx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output_docx, "w") as target:
        for info in infos:
            target.writestr(info, payloads[info.filename])

    print(report)


if __name__ == "__main__":
    main()
