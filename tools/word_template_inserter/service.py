"""Structured preview and execution services for the Word template filler.

The CLI remains the compatibility entry point.  This module provides a
structured API for the desktop GUI so it does not need to parse terminal output.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Callable, Literal

from . import cli as cli_core
from .profiles.generic import fill_generic
from .word import fill_word


Mode = Literal["single", "batch", "directory"]
ProgressCallback = Callable[[int, int, str], None]
ReplacePrompt = Callable[[Path], Literal["retry", "skip", "cancel"]]


class FillCancelled(Exception):
    """Raised when a user cancels a fill operation."""


class SkipTarget(Exception):
    """Raised when a user chooses to skip a locked target."""


@dataclass
class FillRequest:
    mode: Mode
    target_docs: list[Path] = field(default_factory=list)
    target_dir: Path | None = None
    materials: list[Path] = field(default_factory=list)
    target_tags: list[str | None] = field(default_factory=list)
    output_dir: Path | None = None
    overwrite: bool = False


@dataclass
class PreviewResult:
    scanned_count: int
    matched_targets: list[dict] = field(default_factory=list)
    unmatched_targets: list[dict] = field(default_factory=list)
    failures: list[dict] = field(default_factory=list)
    output_conflicts: list[dict] = field(default_factory=list)


@dataclass
class FillResult:
    modified_targets: list[dict] = field(default_factory=list)
    unmatched_targets: list[dict] = field(default_factory=list)
    failures: list[dict] = field(default_factory=list)
    cancelled: bool = False


def _resolve_one(path: Path, suffixes: tuple[str, ...]) -> Path:
    """Resolve a path with an optional supported suffix."""
    path = Path(path)
    if path.is_file() and path.suffix.lower() in suffixes:
        return path.resolve()
    if path.is_file() and path.suffix:
        raise ValueError(
            f"文件格式不受支持：{path}；支持格式为 {', '.join(suffixes)}"
        )
    candidates = [
        Path(f"{path}{suffix}")
        for suffix in suffixes
        if Path(f"{path}{suffix}").is_file()
    ]
    if not candidates:
        raise ValueError(
            f"文件不存在：{path}；已尝试补全 {', '.join(suffixes)}"
        )
    if len(candidates) > 1:
        raise ValueError(
            f"省略格式后匹配到多个文件：{', '.join(map(str, candidates))}"
        )
    return candidates[0].resolve()


def _resolve_request(request: FillRequest) -> FillRequest:
    if request.mode not in {"single", "batch", "directory"}:
        raise ValueError(f"不支持的填充模式：{request.mode}")
    materials = [
        _resolve_one(path, cli_core.MATERIAL_SUFFIXES)
        for path in request.materials
    ]
    if not materials:
        raise ValueError("至少需要一个内容材料文件")
    if request.mode == "directory":
        if len(materials) != 1:
            raise ValueError("目录模式必须且只能指定一个内容材料文件")
        if request.target_dir is None:
            raise ValueError("目录模式必须指定目标目录")
        target_dir = Path(request.target_dir).resolve()
        if not target_dir.is_dir():
            raise ValueError(f"目标目录不存在：{target_dir}")
        targets = cli_core._discover_directory_targets(target_dir, materials[0])
    else:
        targets = [
            _resolve_one(path, cli_core.TARGET_SUFFIXES)
            for path in request.target_docs
        ]
        if not targets:
            raise ValueError("至少需要一个目标 Word 文档")
        if request.mode == "single" and (len(targets) != 1 or len(materials) != 1):
            raise ValueError("单文件模式必须且只能指定一个目标和一个材料")
    if request.mode == "batch" and len(request.target_tags) not in {0, len(materials)}:
        raise ValueError("Tag 映射数量必须与材料文件数量一致")
    if request.mode != "batch" and len(request.target_tags) > 1:
        raise ValueError("当前模式只能指定一个 Tag")
    tags = list(request.target_tags)
    if not tags:
        tags = [None] * len(materials)
    tags = [tag.strip() if isinstance(tag, str) and tag.strip() else None for tag in tags]
    return FillRequest(
        mode=request.mode,
        target_docs=targets,
        target_dir=(Path(request.target_dir).resolve() if request.target_dir else None),
        materials=materials,
        target_tags=tags,
        output_dir=(Path(request.output_dir).resolve() if request.output_dir else None),
        overwrite=request.overwrite,
    )


def _target_output(request: FillRequest, target: Path) -> Path:
    if request.output_dir is None:
        return target
    output_dir = request.output_dir
    if request.mode == "directory" and request.target_dir is not None:
        relative = target.relative_to(request.target_dir)
        return output_dir / relative.parent / f"{target.stem}_填充{target.suffix}"
    return output_dir / f"{target.stem}_填充{target.suffix}"


def _material_plans(request: FillRequest, target: Path) -> tuple[list[dict], list[dict]]:
    counts = cli_core._content_control_tag_counts(target)
    matched: list[dict] = []
    unmatched: list[dict] = []
    for index, (material, tag_value) in enumerate(zip(request.materials, request.target_tags)):
        tag = tag_value or material.stem
        control_count = counts.get(tag, 0)
        item = {
            "material": str(material),
            "tag": tag,
            "control_count": control_count,
            "material_index": index,
        }
        if control_count:
            matched.append(item)
        else:
            unmatched.append(item)
    return matched, unmatched


def preview_fill(request: FillRequest) -> PreviewResult:
    """Resolve inputs and inspect targets without writing any DOCX."""
    resolved = _resolve_request(request)
    result = PreviewResult(scanned_count=len(resolved.target_docs))
    seen_outputs: set[Path] = set()
    for target in resolved.target_docs:
        output = _target_output(resolved, target)
        try:
            matched, unmatched = _material_plans(resolved, target)
            if matched:
                plan = {
                    "target": str(target),
                    "output": str(output),
                    "materials": matched,
                    "unmatched_materials": unmatched,
                }
                result.matched_targets.append(plan)
                if unmatched:
                    result.unmatched_targets.append({
                        "target": str(target),
                        "output": str(output),
                        "materials": unmatched,
                        "partial": True,
                    })
                if resolved.output_dir is not None:
                    if output in seen_outputs:
                        result.output_conflicts.append({
                            "target": str(target),
                            "output": str(output),
                            "reason": "输出路径重复",
                        })
                    seen_outputs.add(output)
                    if output.exists() and not resolved.overwrite:
                        result.output_conflicts.append({
                            "target": str(target),
                            "output": str(output),
                            "reason": "输出文件已存在",
                        })
            else:
                result.unmatched_targets.append({
                    "target": str(target),
                    "output": str(output),
                    "materials": unmatched,
                })
        except Exception as exc:
            result.failures.append({
                "target": str(target),
                "reason": str(exc),
                "error_type": type(exc).__name__,
            })
    return result


def _replace_with_prompt(
    source: Path,
    target: Path,
    prompt: ReplacePrompt | None,
) -> None:
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if prompt is None:
                raise
            choice = prompt(target)
            if choice == "retry":
                continue
            if choice == "skip":
                raise SkipTarget(f"用户跳过被占用的文件：{target}")
            raise FillCancelled(f"用户取消覆盖被占用的文件：{target}")


def execute_fill(
    request: FillRequest,
    *,
    progress: ProgressCallback | None = None,
    cancel_event: Event | None = None,
    replace_prompt: ReplacePrompt | None = None,
    preview: PreviewResult | None = None,
) -> FillResult:
    """Execute a previously previewed request, continuing after file errors."""
    resolved = _resolve_request(request)
    preview = preview or preview_fill(resolved)
    if preview.output_conflicts:
        details = "；".join(
            f"{item['output']}：{item['reason']}"
            for item in preview.output_conflicts
        )
        raise ValueError(f"输出路径存在冲突，未执行填充：{details}")
    result = FillResult(unmatched_targets=list(preview.unmatched_targets))
    total = len(preview.matched_targets)
    for index, plan in enumerate(preview.matched_targets, start=1):
        target = Path(plan["target"])
        output = Path(plan["output"])
        if cancel_event is not None and cancel_event.is_set():
            result.cancelled = True
            break
        if progress:
            progress(index - 1, total, str(target))
        current = target
        try:
            with tempfile.TemporaryDirectory(prefix="word-template-gui-", dir=target.parent) as temporary:
                temporary_root = Path(temporary)
                materials = plan["materials"]
                for material_index, item in enumerate(materials):
                    if cancel_event is not None and cancel_event.is_set():
                        raise FillCancelled("用户取消填充")
                    material = Path(item["material"])
                    next_path = (
                        output
                        if resolved.output_dir is not None and material_index == len(materials) - 1
                        else temporary_root / f"target-{material_index}.docx"
                    )
                    if material.suffix.lower() == ".docx":
                        summary = fill_word(
                            current,
                            material,
                            next_path,
                            target_tag=item["tag"],
                            all_matches=item["control_count"] > 1,
                        )
                    else:
                        summary = fill_generic(
                            current,
                            material,
                            next_path,
                            target_tag=item["tag"],
                            all_matches=item["control_count"] > 1,
                        )
                    current = next_path
                if resolved.output_dir is None:
                    _replace_with_prompt(current, target, replace_prompt)
            result.modified_targets.append({
                "target": str(target),
                "output": str(output),
                "materials": materials,
            })
        except FillCancelled:
            result.cancelled = True
            break
        except SkipTarget as exc:
            result.failures.append({
                "target": str(target),
                "reason": str(exc),
                "error_type": type(exc).__name__,
            })
        except Exception as exc:
            result.failures.append({
                "target": str(target),
                "reason": str(exc),
                "error_type": type(exc).__name__,
            })
    if progress:
        progress(len(result.modified_targets), total, "")
    return result
