from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .bootstrap import bootstrap_registry
from .registry import (
    DEFAULT_REGISTRY_PATH,
    DEFAULT_REPORT_PATH,
    OBJECT_TYPES,
    PROJECT_ROOT,
    STAGE_TYPES,
    TraceabilityError,
    audit_records,
    build_context,
    commit_delta,
    load_registry,
    run_xlsx_export,
    validate_records,
)


def _add_registry_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY_PATH,
        help=f"JSONL 追踪库，默认 {DEFAULT_REGISTRY_PATH}",
    )


def _add_node_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--node",
        default="node",
        help="Node.js 可执行文件；Codex 中使用 workspace dependencies 返回的路径",
    )
    parser.add_argument(
        "--node-modules",
        default=None,
        help="@oai/artifact-tool 所在 node_modules；Codex 中使用 workspace dependencies 返回的路径",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AIS 全周期追踪库工具")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="校验追踪库")
    _add_registry_argument(validate_parser)

    audit_parser = subparsers.add_parser("audit", help="输出覆盖和孤项审计")
    _add_registry_argument(audit_parser)
    audit_parser.add_argument("--output", type=Path)

    context_parser = subparsers.add_parser("context", help="生成 AI 所需追踪上下文")
    _add_registry_argument(context_parser)
    context_parser.add_argument("--id", action="append", default=[])
    context_parser.add_argument(
        "--object-type",
        action="append",
        choices=sorted(OBJECT_TYPES),
        default=[],
    )
    context_parser.add_argument("--document-code")
    context_parser.add_argument("--source-path")
    context_parser.add_argument("--query")
    context_parser.add_argument("--stage", choices=sorted(STAGE_TYPES))
    context_parser.add_argument("--depth", type=int, default=1)
    context_parser.add_argument("--output", type=Path)

    delta_parser = subparsers.add_parser("apply-delta", help="校验并提交 AI 追踪增量")
    _add_registry_argument(delta_parser)
    delta_parser.add_argument("delta", type=Path)
    delta_parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    _add_node_arguments(delta_parser)

    export_parser = subparsers.add_parser("export-xlsx", help="生成只读评审工作簿")
    _add_registry_argument(export_parser)
    export_parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    export_parser.add_argument("--preview-dir", type=Path)
    export_parser.add_argument("--verify", action="store_true")
    _add_node_arguments(export_parser)

    bootstrap_parser = subparsers.add_parser(
        "bootstrap",
        help="确定性导入技术要求并回填现有8个功能",
    )
    _add_registry_argument(bootstrap_parser)
    bootstrap_parser.add_argument("--overwrite", action="store_true")
    bootstrap_parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    bootstrap_parser.add_argument("--no-export", action="store_true")
    _add_node_arguments(bootstrap_parser)
    return parser


def _write_json(data: object, output: Path | None) -> None:
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if output is None:
        print(content, end="")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8", newline="\n")


def run(args: argparse.Namespace) -> int:
    if args.command == "bootstrap":
        bootstrap_registry(args.registry, overwrite=args.overwrite)
        result = validate_records(load_registry(args.registry))
        if not args.no_export:
            run_xlsx_export(
                args.registry,
                args.report,
                node_executable=args.node,
                node_modules=args.node_modules,
            )
        print(
            f"已建立追踪库：{result.object_count} 个对象，"
            f"{result.relation_count} 条关系"
        )
        return 0

    records = load_registry(args.registry)
    if args.command == "validate":
        result = validate_records(records)
        print(
            f"校验通过：{result.object_count} 个对象，"
            f"{result.relation_count} 条关系"
        )
        return 0
    if args.command == "audit":
        validate_records(records)
        _write_json(audit_records(records), args.output)
        return 0
    if args.command == "context":
        validate_records(records)
        context = build_context(
            records,
            ids=args.id,
            object_types=args.object_type,
            document_code=args.document_code,
            source_path=args.source_path,
            query=args.query,
            stage=args.stage,
            depth=args.depth,
        )
        _write_json(context, args.output)
        return 0
    if args.command == "export-xlsx":
        validate_records(records)
        run_xlsx_export(
            args.registry,
            args.output,
            node_executable=args.node,
            node_modules=args.node_modules,
            preview_dir=args.preview_dir,
            verify=args.verify,
        )
        print(f"已生成评审工作簿：{args.output}")
        return 0
    if args.command == "apply-delta":
        delta = json.loads(args.delta.read_text(encoding="utf-8"))
        result = commit_delta(
            args.registry,
            args.report,
            delta,
            project_root=PROJECT_ROOT,
            node_executable=args.node,
            node_modules=args.node_modules,
        )
        print(
            f"增量提交成功：{result.object_count} 个对象，"
            f"{result.relation_count} 条关系"
        )
        return 0
    raise TraceabilityError(f"未实现的命令：{args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (TraceabilityError, json.JSONDecodeError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
