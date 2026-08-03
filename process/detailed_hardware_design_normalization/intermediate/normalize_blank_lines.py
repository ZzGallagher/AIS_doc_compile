from __future__ import annotations

import re
from pathlib import Path


PATH = Path(r"config\detailed_hardware_design.md")
HEADING_RE = re.compile(r"^#{1,6}\s+")


def is_table_row(line: str) -> bool:
    return line.lstrip().startswith("|")


def normalize() -> None:
    raw_lines = PATH.read_text(encoding="utf-8-sig").splitlines()
    # Drop whitespace-only lines while preserving all non-blank content.
    lines = [line.rstrip() for line in raw_lines if line.strip()]

    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if is_table_row(line):
            # Table rows must remain contiguous for word_template_inserter.
            if output and output[-1] != "":
                output.append("")
            while index < len(lines) and is_table_row(lines[index]):
                output.append(lines[index])
                index += 1
            if index < len(lines):
                output.append("")
            continue

        # Each non-table content block is a separate paragraph or heading in
        # this source file, so keep exactly one blank line between blocks.
        if output and output[-1] != "":
            output.append("")
        output.append(line)
        index += 1

    while output and output[-1] == "":
        output.pop()
    PATH.write_text("\n".join(output) + "\n", encoding="utf-8")


if __name__ == "__main__":
    normalize()
