from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

from .profiles.generic import fill_generic
from .word import fill_word


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIRECTORY = PROJECT_ROOT / "output"
TARGET_SUFFIXES = (".docx",)
MATERIAL_SUFFIXES = (".docx", ".md", ".markdown")


def _positive_float(value: str) -> float:
    parsed = float(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("必须大于 0")
    return parsed


def _add_common_paths(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("material", type=Path)
    parser.add_argument(
        "output_docx",
        nargs="?",
        type=Path,
        help=(
            "可选；默认输出到项目 output 目录，"
            "命名为“原文件名_填充.docx”"
        ),
    )


def _add_generic_options(
    parser: argparse.ArgumentParser,
    *,
    target_tag_required: bool = False,
) -> None:
    parser.add_argument(
        "--target-tag",
        action="append",
        required=target_tag_required,
        help=(
            "目标 Tag；可重复指定并按材料文件顺序对应。省略时使用材料文件名（不含扩展名）"
        ),
    )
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
        description=(
            "将人工 Word 纯文字/纯表格材料，或 LLM 受控 Markdown 材料，"
            "填入 Word 模板。"
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    fill_parser = subparsers.add_parser("fill", help="填充一个或多个 Word 模板")
    # Keep the original one-target/one-material positional form. Batch mode
    # uses repeatable --target-doc and --material-file options.
    fill_parser.add_argument("input_docx", nargs="?", type=Path)
    fill_parser.add_argument("material", nargs="?", type=Path)
    fill_parser.add_argument("output_docx", nargs="?", type=Path)
    fill_parser.add_argument(
        "--target-doc", dest="target_docs", action="append", type=Path,
        help="目标 Word 文档；可重复指定",
    )
    fill_parser.add_argument(
        "--target-dir", type=Path,
        help="递归扫描目标目录中的所有 .docx 文件；不能与 --target-doc 或位置参数混用",
    )
    fill_parser.add_argument(
        "--material-file", dest="material_files", action="append", type=Path,
        help="内容材料文件；可重复指定",
    )
    fill_parser.add_argument(
        "--output-dir", type=Path,
        help="批量模式输出目录；默认使用项目 output 目录",
    )
    fill_parser.add_argument(
        "--material-type",
        choices=("auto", "word", "markdown"),
        default="auto",
        help="默认按 .docx、.md/.markdown 扩展名自动识别材料类型",
    )
    fill_parser.add_argument(
        "--profile",
        choices=("generic",),
        help="兼容旧命令；--profile generic 等同于 Markdown 材料",
    )
    _add_generic_options(fill_parser, target_tag_required=False)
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
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("markdown", type=Path)
    parser.add_argument("output_docx", type=Path)
    _add_generic_options(parser, target_tag_required=True)
    return parser


def build_requirements_legacy_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="已停用：人工技术要求应使用 Word 材料直拷路径。"
    )
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("input_markdown", type=Path)
    parser.add_argument("output_docx", type=Path)
    parser.add_argument("--skill-root", type=Path)
    parser.add_argument(
        "--target-tag",
        help="替换此富文本内容控件的内容，并保留控件供后续重复填充。",
    )
    return parser


def _resolved_paths(
    parser: argparse.ArgumentParser,
    input_docx: Path,
    material_path: Path,
    output_docx: Path | None,
    *,
    overwrite: bool,
) -> tuple[Path, Path, Path]:
    resolved_targets, skipped_targets = _resolve_input_files(
        parser, [input_docx], kind="输入 Word", suffixes=TARGET_SUFFIXES
    )
    resolved_materials, skipped_materials = _resolve_input_files(
        parser, [material_path], kind="内容材料", suffixes=MATERIAL_SUFFIXES
    )
    if skipped_targets or skipped_materials:
        parser.error("输入文件省略格式后缀后匹配到多个文件，无法确定唯一文件")
    input_docx = resolved_targets[0]
    material_path = resolved_materials[0]
    output_docx = (
        output_docx.resolve()
        if output_docx is not None
        else (
            DEFAULT_OUTPUT_DIRECTORY
            / f"{input_docx.stem}_填充{input_docx.suffix}"
        ).resolve()
    )
    if not input_docx.is_file():
        parser.error(f"输入 Word 文档不存在：{input_docx}")
    if not material_path.is_file():
        parser.error(f"内容材料不存在：{material_path}")
    if input_docx == material_path:
        parser.error("输入 Word 模板与内容材料必须是两个不同文件")
    if input_docx == output_docx:
        parser.error("输出 Word 路径不能与输入路径相同")
    if output_docx.exists() and not overwrite:
        parser.error(f"输出 Word 文档已存在，不会覆盖：{output_docx}")
    return input_docx, material_path, output_docx


def _run_generic(
    args,
    *,
    input_docx: Path,
    material: Path,
    output_docx: Path,
    target_tag: str,
    all_matches: bool = False,
) -> dict:
    summary = fill_generic(
        input_docx,
        material,
        output_docx,
        target_tag=target_tag,
        normal_style=args.normal_style,
        figure_caption_style=args.figure_caption_style,
        table_caption_style=args.table_caption_style,
        table_style=args.table_style,
        table_cell_style=args.table_cell_style or None,
        image_alignment=args.image_align,
        max_image_width_percent=args.max_image_width_percent,
        max_image_height_inches=args.max_image_height_inches,
        keep_leading_heading=args.keep_leading_heading,
        all_matches=all_matches,
    )
    return summary.to_dict()


def _run_word(
    args,
    *,
    input_docx: Path,
    material: Path,
    output_docx: Path,
    target_tag: str,
    all_matches: bool = False,
) -> dict:
    summary = fill_word(
        input_docx,
        material,
        output_docx,
        target_tag=target_tag,
        all_matches=all_matches,
    )
    return summary.to_dict()


def _material_type(parser: argparse.ArgumentParser, args, material: Path) -> str:
    suffix = material.suffix.lower()
    detected = {
        ".docx": "word",
        ".md": "markdown",
        ".markdown": "markdown",
    }.get(suffix)
    requested = args.material_type
    if requested == "auto":
        if detected is None:
            parser.error(
                "无法识别材料类型；Word 材料使用 .docx，"
                "Markdown 材料使用 .md 或 .markdown"
            )
        requested = detected
    elif detected is not None and detected != requested:
        parser.error(
            f"材料扩展名 {suffix!r} 与 --material-type {requested} 不一致"
        )
    if args.profile == "generic" and requested != "markdown":
        parser.error("--profile generic 只能用于 Markdown 材料")
    return requested


def _resolve_input_files(
    parser: argparse.ArgumentParser,
    inputs: list[Path],
    *,
    kind: str,
    suffixes: tuple[str, ...],
) -> tuple[list[Path], list[dict]]:
    """Resolve optional input suffixes and skip ambiguous basename matches."""
    resolved: list[Path] = []
    resolved_indices: list[tuple[Path, int]] = []
    skipped: list[dict] = []
    for input_index, supplied in enumerate(inputs):
        supplied = Path(supplied)
        suffix = supplied.suffix.lower()
        if suffix in suffixes:
            if not supplied.is_file():
                parser.error(f"{kind} 文件不存在：{supplied.resolve()}")
            resolved_path = supplied.resolve()
            resolved.append(resolved_path)
            resolved_indices.append((resolved_path, input_index))
            continue

        # A filename may contain dots in its stem (for example an RSC1
        # document identifier).  Only a recognized suffix is treated as an
        # explicit extension; otherwise append supported suffixes to the
        # complete supplied name.
        if suffix and supplied.is_file():
            parser.error(
                f"{kind} 文件格式不受支持：{supplied}；"
                f"支持格式为 {', '.join(suffixes)}"
            )

        candidates = [
            Path(f"{supplied}{candidate_suffix}")
            for candidate_suffix in suffixes
            if Path(f"{supplied}{candidate_suffix}").is_file()
        ]
        if not candidates:
            parser.error(
                f"{kind} 文件不存在：{supplied}；"
                f"已尝试补全 {', '.join(suffixes)}"
            )
        if len(candidates) > 1:
            skipped.append(
                {
                    "kind": kind,
                    "stem": supplied.name,
                    "input_indices": [input_index],
                    "files": [str(path.resolve()) for path in candidates],
                    "reason": "省略格式后缀后匹配到多个文件",
                }
            )
            continue
        resolved_path = candidates[0].resolve()
        resolved.append(resolved_path)
        resolved_indices.append((resolved_path, input_index))

    groups: dict[str, list[Path]] = {}
    for path in resolved:
        groups.setdefault(path.stem.casefold(), []).append(path)
    duplicate_groups = {
        stem: paths for stem, paths in groups.items() if len(paths) > 1
    }
    if duplicate_groups:
        duplicate_paths = {
            path
            for paths in duplicate_groups.values()
            for path in paths
        }
        for stem, paths in duplicate_groups.items():
            duplicate_indices = [
                input_index
                for path, input_index in resolved_indices
                if path in paths
            ]
            skipped.append(
                {
                    "kind": kind,
                    "stem": stem,
                    "input_indices": duplicate_indices,
                    "files": [str(path) for path in paths],
                    "reason": "文件名去掉格式后缀后重复",
                }
            )
        resolved = [path for path in resolved if path not in duplicate_paths]
    return resolved, skipped


def _discover_directory_targets(
    target_dir: Path,
    material: Path,
) -> list[Path]:
    """Recursively discover usable Word targets below ``target_dir``."""
    resolved_material = material.resolve()
    targets = []
    for candidate in target_dir.rglob("*"):
        if not candidate.is_file():
            continue
        if candidate.name.startswith("~$"):
            continue
        if candidate.suffix.lower() != ".docx":
            continue
        resolved = candidate.resolve()
        if resolved == resolved_material:
            continue
        targets.append(resolved)
    return sorted(set(targets), key=lambda path: str(path).casefold())


def _content_control_tag_counts(path: Path) -> dict[str, int]:
    """Read non-empty content-control Tag counts from a target document."""
    document = Document(path)
    counts: dict[str, int] = {}
    for sdt in document._element.iter(qn("w:sdt")):
        properties = sdt.find(qn("w:sdtPr"))
        tag = properties.find(qn("w:tag")) if properties is not None else None
        value = tag.get(qn("w:val"), "") if tag is not None else ""
        if value:
            counts[value] = counts.get(value, 0) + 1
    return counts


def _content_control_tags(path: Path) -> list[str]:
    return list(_content_control_tag_counts(path))


def _empty_content_control_tag_counts(path: Path) -> dict[str, int]:
    """Return tagged content controls that contain no visible content.

    A control with an empty paragraph is considered empty.  Tables, drawings,
    and other block content count as content even when they contain no text.
    The result is grouped by Tag so duplicate empty controls are visible in the
    report without losing their count.
    """
    document = Document(path)
    counts: dict[str, int] = {}
    content_blocks = {
        qn("w:tbl"),
        qn("w:drawing"),
        qn("w:pict"),
        qn("w:object"),
        qn("w:txbxContent"),
    }
    for sdt in document._element.iter(qn("w:sdt")):
        properties = sdt.find(qn("w:sdtPr"))
        tag = properties.find(qn("w:tag")) if properties is not None else None
        value = tag.get(qn("w:val"), "") if tag is not None else ""
        if not value:
            continue
        content = sdt.find(qn("w:sdtContent"))
        if content is None:
            continue
        showing_placeholder = (
            properties.find(qn("w:showingPlcHdr"))
            if properties is not None
            else None
        )
        visible_text = "".join(
            node.text or "" for node in content.iter(qn("w:t"))
        ).strip()
        has_block_content = any(node.tag in content_blocks for node in content.iter())
        if showing_placeholder is not None or (not visible_text and not has_block_content):
            counts[value] = counts.get(value, 0) + 1
    return counts


def _batch_inputs(
    parser: argparse.ArgumentParser,
    args,
) -> tuple[list[Path], list[Path], Path | None, Path | None]:
    option_targets = args.target_docs or []
    option_materials = args.material_files or []
    positional = [value for value in (args.input_docx, args.material) if value is not None]
    if args.target_dir is not None:
        if option_targets or positional or args.output_docx is not None:
            parser.error("目录模式请使用 --target-dir/--material-file，不要与其他目标参数混用")
        if len(option_materials) != 1:
            parser.error("目录模式必须且只能指定一个 --material-file")
        return [], option_materials, None, args.target_dir
    if option_targets or option_materials:
        if positional or args.output_docx is not None:
            parser.error("批量模式请使用 --target-doc/--material-file，不要与位置参数混用")
        targets = option_targets
        materials = option_materials
        explicit_output = None
    else:
        if args.input_docx is None or args.material is None:
            parser.error("至少需要一个目标文件和一个内容文件")
        targets = [args.input_docx]
        materials = [args.material]
        explicit_output = args.output_docx
    if not targets:
        parser.error("未指定目标 Word 文件")
    if not materials:
        parser.error("未指定内容材料文件")
    return targets, materials, explicit_output, None


def _material_tags(
    parser: argparse.ArgumentParser,
    targets: list[Path],
    materials: list[Path],
    requested: list[str] | None,
) -> list[str]:
    if requested:
        if len(requested) == 1 and len(materials) > 1:
            parser.error("多个内容文件需要为每个文件分别指定 --target-tag")
        if len(requested) != len(materials):
            parser.error("--target-tag 的数量必须与内容文件数量一致")
        return requested
    inferred = [material.stem for material in materials]
    if len(set(inferred)) != len(inferred):
        parser.error("内容文件名去掉扩展名后必须唯一，才能自动映射 Tag")
    return inferred


def _validate_batch_tags(
    parser: argparse.ArgumentParser,
    targets: list[Path],
    tags: list[str],
) -> None:
    for target in targets:
        counts = _content_control_tag_counts(target)
        for tag in tags:
            count = counts.get(tag, 0)
            if count != 1:
                parser.error(
                    f"目标文档 {target} 中 Tag {tag!r} 应恰好出现 1 次，实际 {count} 次"
                )


def _output_paths(
    parser: argparse.ArgumentParser,
    targets: list[Path],
    explicit_output: Path | None,
    output_dir: Path | None,
    overwrite: bool,
    base_dir: Path | None = None,
) -> tuple[list[Path], bool]:
    in_place = explicit_output is None and output_dir is None
    if explicit_output is not None and len(targets) != 1:
        parser.error("多个目标文件不能使用单个位置输出路径，请使用 --output-dir")
    resolved_targets = [target.resolve() for target in targets]
    directory = (output_dir or DEFAULT_OUTPUT_DIRECTORY).resolve()
    outputs = []
    resolved_base_dir = base_dir.resolve() if base_dir is not None else None
    for target in resolved_targets:
        if in_place:
            outputs.append(target)
        elif explicit_output is not None:
            outputs.append(explicit_output.resolve())
        elif resolved_base_dir is not None:
            try:
                relative = target.relative_to(resolved_base_dir)
            except ValueError as exc:
                raise ValueError(
                    f"目标文件不在扫描目录内，无法生成相对输出路径：{target}"
                ) from exc
            outputs.append(
                directory
                / relative.parent
                / f"{target.stem}_填充{target.suffix}"
            )
        else:
            outputs.append(directory / f"{target.stem}_填充{target.suffix}")
    if len(set(outputs)) != len(outputs):
        parser.error("多个目标文件生成了相同的输出路径，请使用不同的目标文件名或 --output-dir")
    if not in_place and any(output in resolved_targets for output in outputs):
        parser.error("输出路径不能与批量任务中的任何输入目标文件相同")
    for target, output in zip(resolved_targets, outputs):
        if not target.is_file():
            parser.error(f"输入 Word 文档不存在：{target}")
        if not in_place and output.exists() and not overwrite:
            parser.error(f"输出 Word 文档已存在，不会覆盖：{output}")
    return outputs, in_place


def _replace_in_place_with_retry(source: Path, target: Path) -> None:
    """Atomically replace a target, pausing with a Windows retry dialog if locked."""
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError as exc:
            if os.name != "nt":
                raise
            result = ctypes.windll.user32.MessageBoxW(
                None,
                (
                    f"目标文件正在被其他程序占用：\n{target}\n\n"
                    "请关闭 Word/WPS 后点击“重试”继续覆盖，或点击“取消”终止。"
                ),
                "word_template_inserter",
                0x00000005 | 0x00000030,  # MB_RETRYCANCEL | MB_ICONWARNING
            )
            if result != 4:  # IDRETRY
                raise RuntimeError(f"用户取消覆盖被占用的文件：{target}") from exc


def _print_target_reports(
    target_reports: list[dict],
    *,
    stream=None,
) -> None:
    """Print the per-target report in a form suitable for a terminal."""
    if stream is None:
        stream = sys.stderr
    for report in target_reports:
        filled = report["filled"]
        unmatched = report["unmatched_materials"]
        empty_controls = report.get("empty_tag_controls", [])
        empty_control_total = sum(
            item["control_count"] for item in empty_controls
        )
        print(report["target"], file=stream)
        print(f"插入成功 {len(filled)} 个：", file=stream)
        if filled:
            for item in filled:
                print(
                    f"  - {item['tag']} ← {Path(item['material']).name}"
                    f"（{item['control_count']} 个控件）",
                    file=stream,
                )
        else:
            print("  - 无", file=stream)
        print(f"未找到 {len(unmatched)} 个：", file=stream)
        if unmatched:
            for item in unmatched:
                print(
                    f"  - {item['tag']} ← {Path(item['material']).name}",
                    file=stream,
                )
        else:
            print("  - 无", file=stream)
        print(
            f"仍为空的 Tag 控件 {empty_control_total} 个，涉及 {len(empty_controls)} 个 Tag：",
            file=stream,
        )
        if empty_controls:
            for item in empty_controls:
                print(
                    f"  - {item['tag']}（{item['control_count']} 个控件）",
                    file=stream,
                )
        else:
            print("  - 无", file=stream)
        print("---", file=stream)


def _print_directory_report(summary: dict, *, stream=None) -> None:
    """Print the concise report for recursive directory mode."""
    if stream is None:
        stream = sys.stderr
    print(f"材料：{Path(summary['material']).name}", file=stream)
    print(f"Tag：{summary['tag']}", file=stream)
    print(f"扫描目标文件：{summary['scanned_count']} 个", file=stream)
    print(f"实际修改：{summary['modified_count']} 个", file=stream)
    if summary["modified_targets"]:
        target_dir = Path(summary["target_dir"])
        for item in summary["modified_targets"]:
            target = Path(item["target"])
            try:
                display = str(target.relative_to(target_dir))
            except ValueError:
                display = str(target)
            print(
                f"  - {display}（{item['control_count']} 个控件）",
                file=stream,
            )
    else:
        print("  - 无", file=stream)
    print(f"未匹配：{summary['unmatched_count']} 个", file=stream)
    print(f"处理失败：{summary['failed_count']} 个", file=stream)
    print("---", file=stream)


def _run_directory_fill(
    parser: argparse.ArgumentParser,
    args,
    *,
    target_dir: Path,
    materials: list[Path],
) -> int:
    """Fill every recursively discovered target containing one material Tag."""
    target_dir = target_dir.resolve()
    if not target_dir.is_dir():
        parser.error(f"目标目录不存在：{target_dir}")
    if len(materials) != 1:
        parser.error("目录模式必须且只能指定一个内容材料文件")
    material = materials[0]
    if not material.is_file():
        parser.error(f"内容材料不存在：{material}")
    if args.target_tag and len(args.target_tag) != 1:
        parser.error("目录模式只能指定一个 --target-tag")
    tag = args.target_tag[0] if args.target_tag else material.stem
    targets = _discover_directory_targets(target_dir, material)
    outputs, in_place = _output_paths(
        parser,
        targets,
        explicit_output=None,
        output_dir=args.output_dir,
        overwrite=args.overwrite,
        base_dir=target_dir,
    )
    material_type = _material_type(parser, args, material)
    modified_targets: list[dict] = []
    failures: list[dict] = []
    jobs: list[dict] = []
    unmatched_count = 0

    for target_index, (target, output) in enumerate(zip(targets, outputs)):
        try:
            tag_counts = _content_control_tag_counts(target)
            control_count = tag_counts.get(tag, 0)
            if not control_count:
                unmatched_count += 1
                continue
            with tempfile.TemporaryDirectory(
                prefix="word-template-inserter-",
                dir=target.parent,
            ) as temporary:
                temporary_path = Path(temporary) / f"target-{target_index}.docx"
                next_path = output if not in_place else temporary_path
                if material_type == "markdown":
                    result = _run_generic(
                        args,
                        input_docx=target,
                        material=material,
                        output_docx=next_path,
                        target_tag=tag,
                        all_matches=control_count > 1,
                    )
                else:
                    result = _run_word(
                        args,
                        input_docx=target,
                        material=material,
                        output_docx=next_path,
                        target_tag=tag,
                        all_matches=control_count > 1,
                    )
                if in_place:
                    _replace_in_place_with_retry(next_path, target)
            result["output"] = str(output)
            result["material"] = str(material)
            result["control_count"] = control_count
            jobs.append(result)
            modified_targets.append(
                {
                    "target": str(target),
                    "output": str(output),
                    "material": str(material),
                    "tag": tag,
                    "control_count": control_count,
                }
            )
        except Exception as exc:
            failures.append({
                "target": str(target),
                "reason": str(exc),
                "error_type": type(exc).__name__,
            })

    summary = {
        "mode": "directory",
        "material": str(material),
        "target_dir": str(target_dir),
        "tag": tag,
        "scanned_count": len(targets),
        "modified_count": len(modified_targets),
        "unmatched_count": unmatched_count,
        "failed_count": len(failures),
        "modified_targets": modified_targets,
        "failures": failures,
        "jobs": jobs,
    }
    interactive = sys.stdout.isatty()
    report_stream = sys.stdout if interactive else sys.stderr
    if not interactive:
        print(json.dumps(summary, ensure_ascii=False))
    _print_directory_report(summary, stream=report_stream)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_unified_parser()
    args = parser.parse_args(argv)
    try:
        target_inputs, material_inputs, explicit_output, target_dir = _batch_inputs(
            parser, args
        )
        if target_dir is not None:
            materials, skipped_materials = _resolve_input_files(
                parser, material_inputs, kind="内容材料", suffixes=MATERIAL_SUFFIXES
            )
            if skipped_materials or not materials:
                parser.error("目录模式的内容材料必须能唯一确定")
            return _run_directory_fill(
                parser,
                args,
                target_dir=target_dir,
                materials=materials,
            )
        targets, skipped_targets = _resolve_input_files(
            parser, target_inputs, kind="目标 Word", suffixes=TARGET_SUFFIXES
        )
        materials, skipped_materials = _resolve_input_files(
            parser, material_inputs, kind="内容材料", suffixes=MATERIAL_SUFFIXES
        )
        skipped_duplicates = skipped_targets + skipped_materials
        requested_tags = args.target_tag
        skipped_material_indices = {
            index
            for item in skipped_materials
            for index in item.get("input_indices", [item.get("input_index")])
            if index is not None
        }
        if requested_tags and skipped_material_indices:
            requested_tags = [
                tag
                for index, tag in enumerate(requested_tags)
                if index not in skipped_material_indices
            ]
        if not targets or not materials:
            target_reports = [
                {
                    "target": str(target),
                    "output": None,
                    "filled": [],
                    "unmatched_materials": [],
                    "empty_tag_controls": [
                        {"tag": tag, "control_count": count}
                        for tag, count in _empty_content_control_tag_counts(target).items()
                    ],
                }
                for target in targets
            ]
            summary = {
                "targets": len(targets),
                "materials": len(materials),
                "jobs": [],
                "outputs": [],
                "skipped_duplicates": skipped_duplicates,
                "target_reports": target_reports,
            }
            report_stream = sys.stdout if sys.stdout.isatty() else sys.stderr
            if not sys.stdout.isatty():
                print(json.dumps(summary, ensure_ascii=False))
            for item in skipped_duplicates:
                print(
                    f"跳过重名文件（{item['reason']}）：{', '.join(item['files'])}",
                    file=report_stream,
                )
            _print_target_reports(target_reports, stream=report_stream)
            return 0
        for material in materials:
            if not material.is_file():
                parser.error(f"内容材料不存在：{material}")
        for target in targets:
            for material in materials:
                if target == material:
                    parser.error("目标 Word 文档与内容材料必须是不同文件")
        tags = _material_tags(parser, targets, materials, requested_tags)
        outputs, in_place = _output_paths(
            parser,
            targets,
            explicit_output,
            args.output_dir,
            args.overwrite,
        )

        jobs: list[dict] = []
        target_reports: list[dict] = []
        for target_index, (target, output) in enumerate(zip(targets, outputs)):
            tag_counts = _content_control_tag_counts(target)
            matched_materials = []
            unmatched_materials = []
            for material, tag in zip(materials, tags):
                control_count = tag_counts.get(tag, 0)
                if control_count:
                    matched_materials.append((material, tag, control_count))
                else:
                    unmatched_materials.append({
                        "material": str(material),
                        "tag": tag,
                        "reason": "target_tag_not_found",
                    })

            report = {
                "target": str(target),
                "output": str(output) if matched_materials or in_place else None,
                "filled": [],
                "unmatched_materials": unmatched_materials,
                "empty_tag_controls": [],
            }
            if not matched_materials:
                report["empty_tag_controls"] = [
                    {"tag": tag, "control_count": count}
                    for tag, count in _empty_content_control_tag_counts(target).items()
                ]
                target_reports.append(report)
                continue

            # Keep temporary files beside the target. In-place replacement
            # then remains atomic even when the project is on another drive.
            with tempfile.TemporaryDirectory(
                prefix="word-template-inserter-",
                dir=target.parent,
            ) as temporary:
                temporary_root = Path(temporary)
                current = target
                for material_index, (material, tag, control_count) in enumerate(
                    matched_materials
                ):
                    final_step = material_index == len(matched_materials) - 1
                    next_path = output if final_step and not in_place else (
                        temporary_root / f"target-{target_index}-{material_index}.docx"
                    )
                    material_type = _material_type(parser, args, material)
                    if material_type == "markdown":
                        result = _run_generic(
                            args,
                            input_docx=current,
                            material=material,
                            output_docx=next_path,
                            target_tag=tag,
                            all_matches=control_count > 1,
                        )
                    else:
                        result = _run_word(
                            args,
                            input_docx=current,
                            material=material,
                            output_docx=next_path,
                            target_tag=tag,
                            all_matches=control_count > 1,
                        )
                    result["output"] = str(output)
                    result["material"] = str(material)
                    result["control_count"] = control_count
                    current = next_path
                    jobs.append(result)
                    report["filled"].append({
                        "material": str(material),
                        "tag": tag,
                        "control_count": control_count,
                    })
                if in_place:
                    _replace_in_place_with_retry(current, target)
            audit_path = target if in_place else output
            report["empty_tag_controls"] = [
                {"tag": tag, "control_count": count}
                for tag, count in _empty_content_control_tag_counts(audit_path).items()
            ]
            target_reports.append(report)
        interactive = sys.stdout.isatty()
        report_stream = sys.stdout if interactive else sys.stderr
        if not interactive:
            if len(targets) == 1 and len(materials) == 1 and not skipped_duplicates and len(jobs) == 1:
                print(json.dumps(jobs[0], ensure_ascii=False))
            else:
                print(json.dumps({
                    "targets": len(targets),
                    "materials": len(materials),
                    "jobs": jobs,
                    "outputs": [str(output) for output in outputs],
                    "skipped_duplicates": skipped_duplicates,
                    "target_reports": target_reports,
                }, ensure_ascii=False))
        _print_target_reports(target_reports, stream=report_stream)
        for item in skipped_duplicates:
            print(
                f"跳过重名文件（{item['reason']}）：{', '.join(item['files'])}",
                file=report_stream,
            )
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
    args.material = args.markdown
    try:
        result = _run_generic(
            args,
            input_docx=args.input_docx,
            material=args.material,
            output_docx=args.output_docx,
            target_tag=args.target_tag[0],
        )
        result.pop("profile", None)
        result.pop("tables", None)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def requirements_legacy_main(argv: list[str] | None = None) -> int:
    parser = build_requirements_legacy_parser()
    parser.parse_args(argv)
    print(
        "error: requirements Markdown 配置档已停用。"
        "人工提供的技术要求请整理为纯文字或纯表格 DOCX，"
        "再使用统一 fill 命令按 Word 材料直接填入。",
        file=sys.stderr,
    )
    return 2
