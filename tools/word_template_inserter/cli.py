from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .profiles.generic import fill_generic
from .profiles.requirements import fill_requirements


def _positive_float(value: str) -> float:
    parsed = float(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("必须大于 0")
    return parsed


def _add_common_paths(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("markdown", type=Path)
    parser.add_argument("output_docx", type=Path)


def _add_generic_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target-tag")
    parser.add_argument("--normal-style", default="Normal")
    parser.add_argument("--figure-caption-style", default="标题_图")
    parser.add_argument("--table-caption-style", default="标题_表")
    parser.add_argument("--table-style", default="Table Grid")
    parser.add_argument("--table-cell-style", default="表格文字")
    parser.add_argument(
        "--image-align",
        choices=("left", "center", "right"),
        default="left",
    )
    parser.add_argument(
        "--max-image-width-percent",
        type=int,
        choices=range(10, 101),
        default=100,
        metavar="10..100",
    )
    parser.add_argument(
        "--max-image-height-inches",
        type=_positive_float,
        help="图片最大高度（英寸）；省略时只限制最大宽度",
    )
    parser.add_argument(
        "--keep-leading-heading",
        action="store_true",
        help="即使控件前已有同名同级标题，也将 Markdown 的首个标题插入控件",
    )


def build_unified_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="word-template-inserter",
        description="将结构化 Markdown 内容填入 Word 模板。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    fill_parser = subparsers.add_parser("fill", help="填充一个 Word 模板")
    _add_common_paths(fill_parser)
    fill_parser.add_argument(
        "--profile",
        choices=("generic", "requirements"),
        default="generic",
        help="generic 为通用控件；requirements 为既有技术要求章节规则",
    )
    _add_generic_options(fill_parser)
    fill_parser.add_argument(
        "--skill-root",
        type=Path,
        help="requirements 配置档使用的 documents skill 根目录",
    )
    fill_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="允许覆盖已经存在的输出文件",
    )
    return parser


def build_generic_legacy_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "将受控 Markdown 块填入 Word 富文本内容控件，支持标题、正文、"
            "行内图片、图题、表题和基础 GFM 表格。"
        )
    )
    _add_common_paths(parser)
    _add_generic_options(parser)
    parser.get_default("target_tag")
    for action in parser._actions:
        if action.dest == "target_tag":
            action.required = True
    return parser


def build_requirements_legacy_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("input_markdown", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--skill-root", required=True, type=Path)
    parser.add_argument(
        "--target-tag",
        help="替换此富文本内容控件的内容，并保留控件供后续重复填充。",
    )
    return parser


def _resolved_paths(
    parser: argparse.ArgumentParser,
    input_docx: Path,
    markdown_path: Path,
    output_docx: Path,
    *,
    overwrite: bool,
) -> tuple[Path, Path, Path]:
    input_docx = input_docx.resolve()
    markdown_path = markdown_path.resolve()
    output_docx = output_docx.resolve()
    if not input_docx.is_file():
        parser.error(f"输入 Word 文档不存在：{input_docx}")
    if not markdown_path.is_file():
        parser.error(f"Markdown 文档不存在：{markdown_path}")
    if input_docx == output_docx:
        parser.error("输出 Word 路径不能与输入路径相同")
    if output_docx.exists() and not overwrite:
        parser.error(f"输出 Word 文档已存在，不会覆盖：{output_docx}")
    return input_docx, markdown_path, output_docx


def _run_generic(args) -> dict:
    summary = fill_generic(
        args.input_docx,
        args.markdown,
        args.output_docx,
        target_tag=args.target_tag,
        normal_style=args.normal_style,
        figure_caption_style=args.figure_caption_style,
        table_caption_style=args.table_caption_style,
        table_style=args.table_style,
        table_cell_style=args.table_cell_style or None,
        image_alignment=args.image_align,
        max_image_width_percent=args.max_image_width_percent,
        max_image_height_inches=args.max_image_height_inches,
        keep_leading_heading=args.keep_leading_heading,
    )
    return summary.to_dict()


def _run_requirements(args, markdown_attribute: str = "markdown") -> dict:
    summary = fill_requirements(
        args.input_docx,
        getattr(args, markdown_attribute),
        args.output_docx,
        skill_root=args.skill_root,
        target_tag=args.target_tag,
    )
    return summary.to_dict()


def main(argv: list[str] | None = None) -> int:
    parser = build_unified_parser()
    args = parser.parse_args(argv)
    args.input_docx, args.markdown, args.output_docx = _resolved_paths(
        parser,
        args.input_docx,
        args.markdown,
        args.output_docx,
        overwrite=args.overwrite,
    )
    try:
        if args.profile == "generic":
            if not args.target_tag:
                parser.error("generic 配置档必须提供 --target-tag")
            result = _run_generic(args)
        else:
            if not args.skill_root:
                parser.error("requirements 配置档必须提供 --skill-root")
            args.skill_root = args.skill_root.resolve()
            result = _run_requirements(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def generic_legacy_main(argv: list[str] | None = None) -> int:
    parser = build_generic_legacy_parser()
    args = parser.parse_args(argv)
    args.input_docx, args.markdown, args.output_docx = _resolved_paths(
        parser,
        args.input_docx,
        args.markdown,
        args.output_docx,
        overwrite=False,
    )
    try:
        result = _run_generic(args)
        result.pop("profile", None)
        result.pop("tables", None)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def requirements_legacy_main(argv: list[str] | None = None) -> int:
    parser = build_requirements_legacy_parser()
    args = parser.parse_args(argv)
    args.input_docx, args.input_markdown, args.output_docx = _resolved_paths(
        parser,
        args.input_docx,
        args.input_markdown,
        args.output_docx,
        overwrite=True,
    )
    try:
        args.skill_root = args.skill_root.resolve()
        result = _run_requirements(args, "input_markdown")
        print(
            f"已生成：{result['output']}\n"
            f"内容块：{result['blocks']}；表格：{result['tables']}"
        )
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
