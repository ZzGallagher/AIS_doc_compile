"""Command-line entry point for the document agent."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from .inventory import InventoryPaths, build_inventory


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AIS 文档 Agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser(
        "inventory",
        help="只读盘点模板、Tag、Prompt 和人工组件",
    )
    inventory.add_argument(
        "--template-root",
        type=Path,
        default=PROJECT_ROOT / "output",
        help="模板候选目录；当前工程默认使用 output",
    )
    inventory.add_argument(
        "--prompt-root",
        type=Path,
        default=PROJECT_ROOT / "docs_spec",
        help="Prompt 目录；默认 docs_spec",
    )
    inventory.add_argument(
        "--component-root",
        type=Path,
        default=PROJECT_ROOT / "config",
        help="人工组件目录；默认 config",
    )
    inventory.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "process" / "document_agent_inventory",
        help="盘点 JSON 输出目录",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    if args.command != "inventory":
        raise ValueError(f"未实现的命令：{args.command}")

    result = build_inventory(
        InventoryPaths(
            project_root=PROJECT_ROOT,
            template_root=args.template_root,
            prompt_root=args.prompt_root,
            component_root=args.component_root,
            output_dir=args.output_dir,
        )
    )
    summary = result["summary"]
    print(
        "资产盘点完成："
        f"模板 {summary['templates']} 份，"
        f"带 Tag 控件 {summary['tagged_controls']} 个，"
        f"Prompt {summary['prompts']} 份，"
        f"人工组件 {summary['components']} 份，"
        f"未决映射 {summary['unresolved']} 项。"
    )
    print(f"输出目录：{args.output_dir.resolve()}")
    return 1 if summary["scan_errors"] else 0


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
