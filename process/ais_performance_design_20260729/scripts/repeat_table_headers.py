from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from lxml import etree


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def qn(local: str) -> str:
    return f"{{{W}}}{local}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--expected-tables", type=int, required=True)
    args = parser.parse_args()

    if args.input_docx.resolve() == args.output_docx.resolve():
        raise RuntimeError("输入和输出 DOCX 路径必须不同")
    if args.output_docx.exists():
        raise FileExistsError(f"拒绝覆盖已有输出：{args.output_docx}")

    with zipfile.ZipFile(args.input_docx, "r") as source:
        infos = source.infolist()
        payloads = {info.filename: source.read(info.filename) for info in infos}

    document = etree.fromstring(payloads["word/document.xml"])
    controls = document.xpath(
        ".//w:sdt[w:sdtPr/w:tag[@w:val=$tag]]",
        namespaces=NS,
        tag=args.tag,
    )
    if len(controls) != 1:
        raise RuntimeError(
            f"Tag {args.tag!r} 期望 1 个，实际 {len(controls)} 个"
        )
    tables = controls[0].xpath("./w:sdtContent/w:tbl", namespaces=NS)
    if len(tables) != args.expected_tables:
        raise RuntimeError(
            f"目标表格期望 {args.expected_tables} 个，实际 {len(tables)} 个"
        )

    non_splitting_rows = 0
    for table in tables:
        rows = table.findall(qn("tr"))
        if not rows:
            raise RuntimeError("Word 表格没有表头行")
        row = rows[0]
        tr_pr = row.find(qn("trPr"))
        if tr_pr is None:
            tr_pr = etree.Element(qn("trPr"))
            row.insert(0, tr_pr)
        header = tr_pr.find(qn("tblHeader"))
        if header is None:
            header = etree.Element(qn("tblHeader"))
            tr_pr.append(header)
        header.set(qn("val"), "1")
        for body_row in rows:
            body_tr_pr = body_row.find(qn("trPr"))
            if body_tr_pr is None:
                body_tr_pr = etree.Element(qn("trPr"))
                body_row.insert(0, body_tr_pr)
            cant_split = body_tr_pr.find(qn("cantSplit"))
            if cant_split is None:
                cant_split = etree.Element(qn("cantSplit"))
                body_tr_pr.append(cant_split)
            cant_split.set(qn("val"), "1")
            non_splitting_rows += 1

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
            "repeating_table_headers": len(tables),
            "non_splitting_rows": non_splitting_rows,
        }
    )


if __name__ == "__main__":
    main()
