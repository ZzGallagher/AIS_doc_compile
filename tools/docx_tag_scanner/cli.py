"""Command-line interface for the DOCX Tag scanner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from .scanner import ScanResult, scan_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="递归查找 DOCX 文件中的 Word 内容控件 Tag"
    )
    parser.add_argument(
        "tag",
        help="要查找的 Tag，按大小写精确匹配",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="扫描根目录，默认是当前目录",
    )
    parser.add_argument(
        "--matches-only",
        action="store_true",
        help="只显示包含目标 Tag 的 DOCX；默认显示所有扫描结果",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="以 JSON 输出结果，便于脚本处理",
    )
    return parser


def _relative_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _json_payload(root: Path, tag: str, results: list[ScanResult]) -> dict[str, object]:
    return {
        "root": str(root),
        "tag": tag,
        "scanned": len(results),
        "matched_files": sum(
            1 for result in results if result.error is None and (result.count or 0) > 0
        ),
        "total_matches": sum(
            result.count or 0 for result in results if result.error is None
        ),
        "errors": sum(1 for result in results if result.error is not None),
        "files": [
            {
                "path": _relative_path(result.path, root),
                "count": result.count,
                **({"error": result.error} if result.error else {}),
            }
            for result in results
        ],
    }


def _print_text(root: Path, tag: str, results: list[ScanResult], matches_only: bool) -> None:
    matched_files = sum(
        1 for result in results if result.error is None and (result.count or 0) > 0
    )
    total_matches = sum(result.count or 0 for result in results if result.error is None)
    errors = sum(1 for result in results if result.error is not None)

    print(f"扫描目录：{root}")
    print(f"目标 Tag：{tag}")
    print(
        f"共扫描 DOCX：{len(results)} 个；包含目标 Tag：{matched_files} 个；"
        f"Tag 总次数：{total_matches} 次"
    )
    if errors:
        print(f"读取失败：{errors} 个")
    print("结果：")

    visible_results = [
        result
        for result in results
        if not matches_only or result.error is not None or (result.count or 0) > 0
    ]
    if not visible_results:
        print("（没有匹配的 DOCX 文件）")
        return

    for result in visible_results:
        relative = _relative_path(result.path, root)
        if result.error:
            print(f"[错误] {relative}：{result.error}")
        elif result.count:
            print(f"[有]   {relative}：{result.count} 次")
        else:
            print(f"[无]   {relative}：0 次")


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)
    tag = args.tag.strip()
    if not tag:
        parser.error("tag 不能为空")

    root = args.root.resolve()
    try:
        results = scan_directory(root, tag)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(_json_payload(root, tag, results), ensure_ascii=False, indent=2))
    else:
        _print_text(root, tag, results, args.matches_only)
    return 1 if any(result.error for result in results) else 0
