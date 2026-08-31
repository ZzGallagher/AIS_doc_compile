"""Apply one exact, minimal content-control Tag replacement to a DOCX copy."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import zipfile


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("old_tag")
    parser.add_argument("new_tag")
    args = parser.parse_args()

    if args.destination.exists():
        raise FileExistsError(f"目标已存在：{args.destination}")

    tag_pattern = re.compile(
        rb'(<w:tag\b[^>]*\bw:val=")'
        + re.escape(args.old_tag.encode("utf-8"))
        + rb'(")'
    )
    old_literal = args.old_tag.encode("utf-8")
    new_literal = args.new_tag.encode("utf-8")
    replacements = 0
    changed_parts: list[str] = []
    args.destination.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(args.source, "r") as source_package:
        with zipfile.ZipFile(args.destination, "x") as destination_package:
            for info in source_package.infolist():
                data = source_package.read(info.filename)
                if info.filename.lower().endswith(".xml"):
                    data, count = tag_pattern.subn(rb"\1" + new_literal + rb"\2", data)
                    if count:
                        replacements += count
                        changed_parts.append(info.filename)
                destination_package.writestr(info, data)

    if replacements != 1:
        args.destination.unlink(missing_ok=True)
        raise ValueError(f"旧 Tag 应恰好出现1次，实际替换 {replacements} 次")

    with zipfile.ZipFile(args.destination, "r") as package:
        bad_entry = package.testzip()
        if bad_entry:
            raise ValueError(f"候选 DOCX CRC 校验失败：{bad_entry}")
        old_count = 0
        new_count = 0
        for info in package.infolist():
            if not info.filename.lower().endswith(".xml"):
                continue
            data = package.read(info.filename)
            old_count += data.count(old_literal)
            new_count += data.count(new_literal)

    if old_count != 0 or new_count != 1:
        raise ValueError(
            f"候选 DOCX Tag 验证失败：old={old_count}, new={new_count}"
        )

    print(
        json.dumps(
            {
                "source": str(args.source.resolve()),
                "destination": str(args.destination.resolve()),
                "old_tag": args.old_tag,
                "new_tag": args.new_tag,
                "replacements": replacements,
                "changed_parts": changed_parts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
