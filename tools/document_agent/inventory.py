"""Read-only inventory of document-agent assets.

Input trees are only opened for reading. The five JSON reports are written to
the dedicated process directory supplied by the caller.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Iterable
import xml.etree.ElementTree as ET
import zipfile


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14_NS = "http://schemas.microsoft.com/office/word/2010/wordml"
W = f"{{{W_NS}}}"
W14 = f"{{{W14_NS}}}"

CONTROL_TYPES = {
    f"{W}citation": "citation",
    f"{W}comboBox": "combo_box",
    f"{W}date": "date",
    f"{W}docPartList": "document_part_list",
    f"{W}docPartObj": "document_part",
    f"{W}dropDownList": "drop_down_list",
    f"{W}equation": "equation",
    f"{W}group": "group",
    f"{W}picture": "picture",
    f"{W}text": "plain_text",
    f"{W14}checkbox": "checkbox",
}

COMPONENT_SUFFIXES = {".docx", ".md", ".markdown", ".json"}
EXCLUDED_COMPONENT_PARTS = {"traceability", "agent"}
EXCLUDED_COMPONENT_NAMES = {"需求追踪关系.md"}
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class InventoryPaths:
    project_root: Path
    template_root: Path
    prompt_root: Path
    component_root: Path
    output_dir: Path

    def resolved(self) -> "InventoryPaths":
        return InventoryPaths(
            project_root=self.project_root.resolve(),
            template_root=self.template_root.resolve(),
            prompt_root=self.prompt_root.resolve(),
            component_root=self.component_root.resolve(),
            output_dir=self.output_dir.resolve(),
        )


def _require_directory(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{label}不存在：{path}")
    if not path.is_dir():
        raise NotADirectoryError(f"{label}不是目录：{path}")


def _project_path(path: Path, project_root: Path) -> str:
    try:
        return path.resolve().relative_to(project_root).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _root_relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(value: str) -> str:
    value = value.strip().casefold()
    value = re.sub(r"_prompt$", "", value)
    value = re.sub(r"[\s\-]+", "_", value)
    return value


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _control_type(properties: ET.Element) -> str:
    for child in properties:
        detected = CONTROL_TYPES.get(child.tag)
        if detected:
            return detected
    return "rich_text"


def _placement(ancestors: list[ET.Element]) -> str:
    names = [_local_name(element.tag) for element in ancestors]
    if "p" in names:
        return "inline"
    if "tr" in names and "tc" not in names:
        return "row"
    if any(name in {"body", "hdr", "ftr", "tc", "footnote", "endnote"} for name in names):
        return "block"
    return "unknown"


def _attribute(element: ET.Element | None, name: str = "val") -> str | None:
    if element is None:
        return None
    return element.attrib.get(f"{W}{name}")


def _inspect_sdt(
    element: ET.Element,
    ancestors: list[ET.Element],
    part_name: str,
    ordinal: int,
) -> dict[str, Any]:
    properties = element.find(f"{W}sdtPr")
    if properties is None:
        return {
            "ordinal": ordinal,
            "part": part_name,
            "tag": None,
            "alias": None,
            "control_type": "invalid",
            "placement": _placement(ancestors),
            "markdown_fillable": False,
            "error": "缺少 w:sdtPr",
        }

    tag = _attribute(properties.find(f"{W}tag"))
    alias = _attribute(properties.find(f"{W}alias"))
    control_type = _control_type(properties)
    placement = _placement(ancestors)
    result = {
        "ordinal": ordinal,
        "part": part_name,
        "tag": tag or None,
        "alias": alias or None,
        "control_type": control_type,
        "placement": placement,
        "markdown_fillable": bool(tag) and control_type == "rich_text" and placement == "block",
    }
    if control_type == "document_part":
        document_part = properties.find(f"{W}docPartObj")
        gallery = (
            _attribute(document_part.find(f"{W}docPartGallery"))
            if document_part is not None
            else None
        )
        result["document_part_gallery"] = gallery
        if gallery == "Table of Contents":
            result["system_role"] = "table_of_contents"
    return result


def _walk_controls(
    element: ET.Element,
    ancestors: list[ET.Element],
    part_name: str,
    controls: list[dict[str, Any]],
) -> None:
    if element.tag == f"{W}sdt":
        controls.append(_inspect_sdt(element, ancestors, part_name, len(controls) + 1))
    ancestors.append(element)
    for child in element:
        _walk_controls(child, ancestors, part_name, controls)
    ancestors.pop()


def _scan_template_controls(path: Path) -> list[dict[str, Any]]:
    controls: list[dict[str, Any]] = []
    try:
        with zipfile.ZipFile(path, "r") as package:
            members = sorted(
                member.filename
                for member in package.infolist()
                if not member.is_dir()
                and member.filename.startswith("word/")
                and member.filename.lower().endswith(".xml")
            )
            for member in members:
                try:
                    root = ET.fromstring(package.read(member))
                except ET.ParseError as exc:
                    raise ValueError(f"XML 部件解析失败：{member}（{exc}）") from exc
                _walk_controls(root, [], member, controls)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"不是有效的 DOCX/ZIP 文件（{exc}）") from exc
    except OSError as exc:
        raise ValueError(f"文件读取失败（{exc}）") from exc
    return controls


def _document_tags(controls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for control in controls:
        if control.get("tag"):
            grouped[control["tag"]].append(control)
    return [
        {
            "tag": tag,
            "count": len(items),
            "control_types": sorted({item["control_type"] for item in items}),
            "placements": sorted({item["placement"] for item in items}),
            "markdown_fillable_count": sum(bool(item["markdown_fillable"]) for item in items),
        }
        for tag, items in sorted(grouped.items(), key=lambda pair: pair[0].casefold())
    ]


def _first_heading(path: Path) -> str | None:
    try:
        with path.open("r", encoding="utf-8-sig") as stream:
            for line in stream:
                stripped = line.strip()
                if stripped.startswith("# "):
                    return stripped[2:].strip() or None
    except UnicodeDecodeError:
        return None
    return None


def _json_keys(path: Path) -> tuple[list[str], str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [], str(exc)
    if isinstance(data, dict):
        return sorted(str(key) for key in data), None
    return [], None


def _base_metadata(path: Path, root: Path, project_root: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": _project_path(path, project_root),
        "root_relative_path": _root_relative(path, root),
        "name": path.name,
        "stem": path.stem,
        "size_bytes": stat.st_size,
        "sha256": _sha256(path),
    }


def _iter_files(root: Path, suffixes: set[str]) -> Iterable[Path]:
    return sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.suffix.casefold() in suffixes
            and not path.name.startswith("~$")
        ),
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )


def _inventory_templates(paths: InventoryPaths) -> tuple[dict[str, Any], dict[str, Any]]:
    templates: list[dict[str, Any]] = []
    tag_files: list[dict[str, Any]] = []
    for path in _iter_files(paths.template_root, {".docx"}):
        metadata = _base_metadata(path, paths.template_root, paths.project_root)
        template = {**metadata, "asset_role": "template_candidate"}
        try:
            controls = _scan_template_controls(path)
        except ValueError as exc:
            template["scan_error"] = str(exc)
            tag_files.append({"template_path": metadata["path"], "scan_error": str(exc), "controls": [], "tags": []})
        else:
            tagged = [control for control in controls if control.get("tag")]
            template.update(
                {
                    "content_controls": len(controls),
                    "tagged_content_controls": len(tagged),
                    "unique_tags": len({control["tag"] for control in tagged}),
                }
            )
            tag_files.append(
                {
                    "template_path": metadata["path"],
                    "content_control_count": len(controls),
                    "tagged_content_control_count": len(tagged),
                    "untagged_content_control_count": len(controls) - len(tagged),
                    "system_content_control_count": sum(
                        bool(control.get("system_role")) for control in controls
                    ),
                    "controls": controls,
                    "tags": _document_tags(controls),
                }
            )
        templates.append(template)

    common = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    return (
        {
            **common,
            "template_root": _project_path(paths.template_root, paths.project_root),
            "count": len(templates),
            "templates": templates,
        },
        {
            **common,
            "template_root": _project_path(paths.template_root, paths.project_root),
            "template_count": len(tag_files),
            "files": tag_files,
        },
    )


def _inventory_prompts(paths: InventoryPaths) -> dict[str, Any]:
    prompts = []
    for path in _iter_files(paths.prompt_root, {".md", ".markdown"}):
        if not path.stem.casefold().endswith("_prompt"):
            continue
        metadata = _base_metadata(path, paths.prompt_root, paths.project_root)
        prompt_id = re.sub(r"_prompt$", "", path.stem, flags=re.IGNORECASE)
        prompts.append(
            {
                **metadata,
                "prompt_id": prompt_id,
                "match_key": _canonical(prompt_id),
                "title": _first_heading(path),
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "prompt_root": _project_path(paths.prompt_root, paths.project_root),
        "count": len(prompts),
        "prompts": prompts,
    }


def _component_is_excluded(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    if any(part.casefold() in EXCLUDED_COMPONENT_PARTS for part in relative.parts[:-1]):
        return True
    return path.name in EXCLUDED_COMPONENT_NAMES


def _inventory_components(paths: InventoryPaths) -> dict[str, Any]:
    components = []
    for path in _iter_files(paths.component_root, COMPONENT_SUFFIXES):
        if _component_is_excluded(path, paths.component_root):
            continue
        metadata = _base_metadata(path, paths.component_root, paths.project_root)
        kind = {
            ".docx": "word_fragment",
            ".md": "markdown",
            ".markdown": "markdown",
            ".json": "json_data",
        }[path.suffix.casefold()]
        match_keys = {_canonical(path.stem)}
        item: dict[str, Any] = {
            **metadata,
            "component_id": path.stem,
            "component_type": kind,
        }
        if kind == "json_data":
            keys, error = _json_keys(path)
            item["top_level_keys"] = keys
            match_keys.update(_canonical(key) for key in keys)
            if error:
                item["parse_error"] = error
        item["match_keys"] = sorted(match_keys)
        components.append(item)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "component_root": _project_path(paths.component_root, paths.project_root),
        "excluded_roots": sorted(EXCLUDED_COMPONENT_PARTS),
        "count": len(components),
        "components": components,
    }


def _build_unresolved(
    templates: dict[str, Any],
    tags: dict[str, Any],
    prompts: dict[str, Any],
    components: dict[str, Any],
) -> dict[str, Any]:
    tag_occurrences: dict[str, list[dict[str, Any]]] = defaultdict(list)
    untagged_controls: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for file_record in tags["files"]:
        if file_record.get("scan_error"):
            unresolved.append(
                {
                    "issue": "template_scan_error",
                    "template_path": file_record["template_path"],
                    "detail": file_record["scan_error"],
                }
            )
            continue
        for control in file_record["controls"]:
            if control.get("tag"):
                tag_occurrences[_canonical(control["tag"])].append(
                    {
                        "template_path": file_record["template_path"],
                        "tag": control["tag"],
                        "ordinal": control["ordinal"],
                        "control_type": control["control_type"],
                        "placement": control["placement"],
                    }
                )
            elif not control.get("system_role"):
                untagged_controls.append(
                    {
                        "template_path": file_record["template_path"],
                        "ordinal": control["ordinal"],
                        "part": control["part"],
                        "alias": control.get("alias"),
                        "control_type": control["control_type"],
                        "placement": control["placement"],
                    }
                )

    prompt_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for prompt in prompts["prompts"]:
        prompt_index[prompt["match_key"]].append(prompt)

    component_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for component in components["components"]:
        for key in component["match_keys"]:
            component_index[key].append(component)

    for key, occurrences in sorted(tag_occurrences.items()):
        exact_prompts = prompt_index.get(key, [])
        exact_components = component_index.get(key, [])
        issues = []
        if not exact_prompts and not exact_components:
            issues.append("tag_without_exact_asset")
        if len(exact_prompts) > 1:
            issues.append("multiple_exact_prompts")
        if len(exact_components) > 1:
            issues.append("multiple_exact_components")
        if issues:
            unresolved.append(
                {
                    "issue": "tag_mapping_unresolved",
                    "match_key": key,
                    "tags": sorted({item["tag"] for item in occurrences}),
                    "templates": sorted({item["template_path"] for item in occurrences}),
                    "occurrences": len(occurrences),
                    "exact_prompts": [item["path"] for item in exact_prompts],
                    "exact_components": sorted({item["path"] for item in exact_components}),
                    "reasons": issues,
                }
            )

    for key, matching_prompts in sorted(prompt_index.items()):
        occurrences = tag_occurrences.get(key, [])
        if not occurrences:
            unresolved.append(
                {
                    "issue": "prompt_without_exact_tag",
                    "match_key": key,
                    "prompts": [item["path"] for item in matching_prompts],
                }
            )

    if untagged_controls:
        unresolved.append(
            {
                "issue": "content_controls_without_tag",
                "count": len(untagged_controls),
                "controls": untagged_controls,
            }
        )

    counts = Counter(item["issue"] for item in unresolved)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "matching_policy": (
            "仅按 Tag、Prompt ID、组件文件名或 JSON 顶层键的规范化精确值建立候选关系；"
            "不进行语义或模糊推断。无 Tag 模板、已识别的系统控件、同一 Tag 跨模板复用或"
            "单模板内重复出现均作为资产事实记录，不单独判为未决映射。"
        ),
        "count": len(unresolved),
        "issue_counts": dict(sorted(counts.items())),
        "items": unresolved,
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def _build_untagged_controls(tags: dict[str, Any]) -> dict[str, Any]:
    controls = []
    for file_record in tags["files"]:
        for control in file_record["controls"]:
            if control.get("tag"):
                continue
            controls.append(
                {
                    "template_path": file_record["template_path"],
                    "ordinal": control["ordinal"],
                    "part": control["part"],
                    "alias": control.get("alias"),
                    "control_type": control["control_type"],
                    "placement": control["placement"],
                    "document_part_gallery": control.get("document_part_gallery"),
                    "system_role": control.get("system_role"),
                }
            )
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(controls),
        "system_control_count": sum(bool(item.get("system_role")) for item in controls),
        "items": controls,
    }


def build_inventory(raw_paths: InventoryPaths) -> dict[str, Any]:
    paths = raw_paths.resolved()
    _require_directory(paths.template_root, "模板目录")
    _require_directory(paths.prompt_root, "Prompt 目录")
    _require_directory(paths.component_root, "人工组件目录")

    templates, tags = _inventory_templates(paths)
    prompts = _inventory_prompts(paths)
    components = _inventory_components(paths)
    unresolved = _build_unresolved(templates, tags, prompts, components)
    untagged_controls = _build_untagged_controls(tags)

    outputs = {
        "templates.json": templates,
        "tags.json": tags,
        "prompts.json": prompts,
        "components.json": components,
        "untagged_content_controls.json": untagged_controls,
        "unresolved_mappings.json": unresolved,
    }
    for name, payload in outputs.items():
        _write_json(paths.output_dir / name, payload)

    scan_errors = sum(bool(item.get("scan_error")) for item in templates["templates"])
    tagged_controls = sum(
        item.get("tagged_content_control_count", 0) for item in tags["files"]
    )
    summary = {
        "templates": templates["count"],
        "tagged_controls": tagged_controls,
        "prompts": prompts["count"],
        "components": components["count"],
        "unresolved": unresolved["count"],
        "scan_errors": scan_errors,
    }
    return {"summary": summary, "outputs": outputs}
