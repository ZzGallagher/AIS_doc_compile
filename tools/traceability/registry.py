from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY_PATH = PROJECT_ROOT / "config" / "traceability" / "registry.jsonl"
DEFAULT_REPORT_PATH = (
    PROJECT_ROOT / "config" / "traceability" / "AIS全周期追踪矩阵.xlsx"
)

SCHEMA_VERSION = 1
OBJECT_TYPES = {
    "REQ",
    "FUN",
    "PER",
    "IF",
    "SW-CMP",
    "SW-UNIT",
    "CI",
    "DBG",
    "TC",
    "TR",
    "DEF",
}
REQUIREMENT_CATEGORIES = {
    "GEN",
    "FUN",
    "PER",
    "IF",
    "PHY",
    "SW",
    "QUAL",
    "ENV",
    "SCH",
    "ACC",
    "DEL",
    "SVC",
}
RELATION_TYPES = {
    "derived_from",
    "realized_by",
    "allocated_to",
    "implemented_by",
    "verified_by",
    "evidenced_by",
    "affected_by",
}

# `from_id` and `to_id` preserve the relation's record-level semantics.  Most
# relations are recorded from an upstream object to a downstream object, but
# `derived_from` is intentionally recorded as `derived object -> source
# object` so that the source object is explicit at the right-hand endpoint.
# Reports and coverage checks must therefore use this semantic direction
# instead of assuming that every relation is stored upstream-to-downstream.
SEMANTIC_REVERSED_RELATIONS = {"derived_from"}
STATUSES = {"active", "inactive"}
DESIGN_TYPES = {"FUN", "PER", "IF", "SW-CMP", "SW-UNIT", "CI"}

ID_PATTERNS = {
    "REQ": re.compile(
        rf"^REQ-({'|'.join(sorted(REQUIREMENT_CATEGORIES))})-\d{{3,}}$"
    ),
    "FUN": re.compile(r"^FUN-\d{3,}$"),
    "PER": re.compile(r"^PER-\d{3,}$"),
    "IF": re.compile(r"^IF-\d{3,}$"),
    "SW-CMP": re.compile(r"^SW-CMP-\d{3,}$"),
    "SW-UNIT": re.compile(r"^SW-UNIT-\d{3,}$"),
    "CI": re.compile(r"^CI-\d{3,}$"),
    "DBG": re.compile(r"^DBG-\d{3,}$"),
    "TC": re.compile(r"^TC-\d{3,}$"),
    "TR": re.compile(r"^TR-\d{3,}$"),
    "DEF": re.compile(r"^DEF-\d{3,}$"),
}

ALLOWED_RELATION_ENDPOINTS = {
    "derived_from": (OBJECT_TYPES, OBJECT_TYPES),
    "realized_by": (
        {"REQ"},
        {"FUN", "PER", "IF", "SW-CMP", "SW-UNIT"},
    ),
    "allocated_to": (
        {"FUN", "PER", "IF"},
        {"SW-CMP", "SW-UNIT", "CI"},
    ),
    "implemented_by": (
        {"REQ", "FUN", "PER", "IF", "SW-CMP", "SW-UNIT"},
        {"SW-CMP", "SW-UNIT", "CI"},
    ),
    "verified_by": (
        {"REQ", "FUN", "PER", "IF", "SW-CMP", "SW-UNIT", "CI"},
        {"TC"},
    ),
    "evidenced_by": ({"DBG", "TC"}, {"TR"}),
    "affected_by": (OBJECT_TYPES - {"DEF"}, {"DEF"}),
}

STAGE_TYPES = {
    "requirements": {"REQ"},
    "function-design": {"REQ", "FUN"},
    "performance-design": {"REQ", "FUN", "PER"},
    "interface-design": {"REQ", "FUN", "IF"},
    "software-design": {"REQ", "FUN", "PER", "IF", "SW-CMP", "SW-UNIT"},
    "development": {"REQ", "FUN", "PER", "IF", "SW-CMP", "SW-UNIT", "CI"},
    "debugging": {
        "REQ",
        "FUN",
        "PER",
        "IF",
        "SW-CMP",
        "SW-UNIT",
        "CI",
        "DBG",
        "DEF",
    },
    "testing": OBJECT_TYPES,
}


class TraceabilityError(ValueError):
    """追踪库内容或操作不满足约束。"""


@dataclass(frozen=True)
class ValidationResult:
    object_count: int
    relation_count: int
    warnings: tuple[str, ...]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_registry(path: Path = DEFAULT_REGISTRY_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        raise TraceabilityError(f"追踪库不存在：{path}")
    records: list[dict[str, Any]] = []
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise TraceabilityError(
                f"第 {line_number} 行不是有效 JSON：{exc.msg}"
            ) from exc
        if not isinstance(record, dict):
            raise TraceabilityError(f"第 {line_number} 行必须是 JSON 对象")
        records.append(record)
    return records


def serialize_records(records: Sequence[dict[str, Any]]) -> str:
    return "".join(
        json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        for record in sort_records(records)
    )


def sort_records(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    def natural_id(value: str) -> tuple[str, int, str]:
        match = re.match(r"^(.*?)-(\d+)$", value)
        if not match:
            return value, -1, value
        return match.group(1), int(match.group(2)), value

    objects = sorted(
        (record for record in records if record.get("record_type") == "object"),
        key=lambda item: natural_id(str(item.get("id", ""))),
    )
    relations = sorted(
        (record for record in records if record.get("record_type") == "relation"),
        key=lambda item: natural_id(str(item.get("id", ""))),
    )
    other = [
        record
        for record in records
        if record.get("record_type") not in {"object", "relation"}
    ]
    return [*objects, *relations, *other]


def _require_text(
    record: dict[str, Any],
    field: str,
    label: str,
    errors: list[str],
) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{label} 缺少非空字段 {field}")
        return ""
    return value


def _resolve_source_path(source_path: str, project_root: Path) -> Path:
    path = Path(source_path)
    return path if path.is_absolute() else project_root / path


def _validate_source(
    record: dict[str, Any],
    label: str,
    project_root: Path,
    errors: list[str],
) -> None:
    source = record.get("source")
    if not isinstance(source, dict):
        errors.append(f"{label} 缺少 source 对象")
        return
    for field in ("document_code", "path", "locator"):
        if not isinstance(source.get(field), str) or not source[field].strip():
            errors.append(f"{label} 的 source.{field} 不能为空")
    source_text = source.get("text")
    source_hash = source.get("sha256")
    if not isinstance(source_text, str) or not source_text:
        errors.append(f"{label} 的 source.text 不能为空")
        return
    if source_hash != text_sha256(source_text):
        errors.append(f"{label} 的 source.sha256 与 source.text 不一致")
    source_path = source.get("path")
    if not isinstance(source_path, str) or not source_path:
        return
    resolved = _resolve_source_path(source_path, project_root)
    if not resolved.is_file():
        errors.append(f"{label} 的来源文件不存在：{source_path}")
        return
    try:
        file_text = resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        errors.append(f"{label} 的来源文件不是 UTF-8 文本：{source_path}")
        return
    if source_text not in file_text:
        errors.append(f"{label} 的 source.text 无法在来源文件中原样定位")


def _validate_object(
    record: dict[str, Any],
    project_root: Path,
    errors: list[str],
) -> None:
    object_id = _require_text(record, "id", "对象", errors)
    label = f"对象 {object_id or '<unknown>'}"
    object_type = _require_text(record, "object_type", label, errors)
    if object_type not in OBJECT_TYPES:
        errors.append(f"{label} 的 object_type 无效：{object_type}")
    elif object_id and not ID_PATTERNS[object_type].fullmatch(object_id):
        errors.append(f"{label} 的编号格式与 object_type 不匹配")
    category = record.get("category")
    if object_type == "REQ":
        if category not in REQUIREMENT_CATEGORIES:
            errors.append(f"{label} 的需求类别无效：{category}")
        elif object_id and not object_id.startswith(f"REQ-{category}-"):
            errors.append(f"{label} 的编号类别与 category 不一致")
    elif category not in (None, ""):
        errors.append(f"{label} 不是需求对象，不应设置 category")
    _require_text(record, "name", label, errors)
    _require_text(record, "version", label, errors)
    _require_text(record, "baseline", label, errors)
    status = _require_text(record, "status", label, errors)
    if status and status not in STATUSES:
        errors.append(f"{label} 的 status 无效：{status}")
    _validate_source(record, label, project_root, errors)


def _validate_relation(
    record: dict[str, Any],
    objects: dict[str, dict[str, Any]],
    project_root: Path,
    errors: list[str],
) -> None:
    relation_id = _require_text(record, "id", "关系", errors)
    label = f"关系 {relation_id or '<unknown>'}"
    if relation_id and not re.fullmatch(r"REL-\d{4,}", relation_id):
        errors.append(f"{label} 的编号格式无效")
    relation_type = _require_text(record, "relation_type", label, errors)
    from_id = _require_text(record, "from_id", label, errors)
    to_id = _require_text(record, "to_id", label, errors)
    status = _require_text(record, "status", label, errors)
    if status and status not in STATUSES:
        errors.append(f"{label} 的 status 无效：{status}")
    if relation_type not in RELATION_TYPES:
        errors.append(f"{label} 的 relation_type 无效：{relation_type}")
    if from_id not in objects:
        errors.append(f"{label} 的 from_id 不存在：{from_id}")
    if to_id not in objects:
        errors.append(f"{label} 的 to_id 不存在：{to_id}")
    if from_id and from_id == to_id:
        errors.append(f"{label} 不允许自关联")
    if relation_type in ALLOWED_RELATION_ENDPOINTS and from_id in objects and to_id in objects:
        allowed_from, allowed_to = ALLOWED_RELATION_ENDPOINTS[relation_type]
        from_type = objects[from_id]["object_type"]
        to_type = objects[to_id]["object_type"]
        if from_type not in allowed_from or to_type not in allowed_to:
            errors.append(
                f"{label} 的端点类型不允许：{from_type} {relation_type} {to_type}"
            )
        if status == "active" and (
            objects[from_id].get("status") != "active"
            or objects[to_id].get("status") != "active"
        ):
            errors.append(f"{label} 为活动关系，但引用了非活动对象")
    _validate_source(record, label, project_root, errors)


def _active_graph(
    records: Sequence[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    objects = {
        record["id"]: record
        for record in records
        if record.get("record_type") == "object" and record.get("status") == "active"
    }
    relations = [
        record
        for record in records
        if record.get("record_type") == "relation"
        and record.get("status") == "active"
        and record.get("from_id") in objects
        and record.get("to_id") in objects
    ]
    return objects, relations


def _find_cycle(
    objects: dict[str, dict[str, Any]],
    relations: Sequence[dict[str, Any]],
) -> list[str]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {object_id: 0 for object_id in objects}
    for relation in relations:
        source, target = _semantic_endpoints(relation)
        adjacency[source].append(target)
        indegree[target] += 1
    queue = deque(object_id for object_id, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for target in adjacency[current]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if visited == len(objects):
        return []
    return sorted(object_id for object_id, degree in indegree.items() if degree > 0)


def _semantic_endpoints(relation: dict[str, Any]) -> tuple[str, str]:
    """Return the semantic upstream and downstream endpoints of a relation."""
    if relation.get("relation_type") in SEMANTIC_REVERSED_RELATIONS:
        return relation["to_id"], relation["from_id"]
    return relation["from_id"], relation["to_id"]


def _semantic_adjacency(
    relations: Sequence[dict[str, Any]],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    outgoing: dict[str, list[str]] = defaultdict(list)
    incoming: dict[str, list[str]] = defaultdict(list)
    for relation in relations:
        source, target = _semantic_endpoints(relation)
        outgoing[source].append(target)
        incoming[target].append(source)
    return outgoing, incoming


def _require_design_traceability(
    objects: dict[str, dict[str, Any]],
    relations: Sequence[dict[str, Any]],
    errors: list[str],
) -> None:
    adjacency, _ = _semantic_adjacency(relations)
    reachable: set[str] = set()
    queue = deque(
        object_id
        for object_id, record in objects.items()
        if record["object_type"] == "REQ"
    )
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        queue.extend(adjacency[current])
    for object_id, record in objects.items():
        if record["object_type"] in DESIGN_TYPES and object_id not in reachable:
            errors.append(f"设计对象 {object_id} 无法追溯到任何活动需求")

    verified_targets = {
        relation["to_id"]
        for relation in relations
        if relation["relation_type"] == "verified_by"
    }
    for object_id, record in objects.items():
        if record["object_type"] == "TC" and object_id not in verified_targets:
            errors.append(f"测试用例 {object_id} 没有验证对象")


def validate_records(
    records: Sequence[dict[str, Any]],
    *,
    project_root: Path = PROJECT_ROOT,
) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    objects: dict[str, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []

    for index, record in enumerate(records, start=1):
        record_type = record.get("record_type")
        record_id = record.get("id")
        if record.get("schema_version") != SCHEMA_VERSION:
            errors.append(f"第 {index} 条记录的 schema_version 必须为 {SCHEMA_VERSION}")
        if not isinstance(record_id, str) or not record_id:
            errors.append(f"第 {index} 条记录缺少 id")
        elif record_id in seen_ids:
            errors.append(f"重复编号：{record_id}")
        else:
            seen_ids.add(record_id)
        if record_type == "object":
            _validate_object(record, project_root, errors)
            if isinstance(record_id, str) and record_id:
                objects[record_id] = record
        elif record_type == "relation":
            relations.append(record)
        else:
            errors.append(f"第 {index} 条记录的 record_type 无效：{record_type}")

    for relation in relations:
        _validate_relation(relation, objects, project_root, errors)

    active_objects, active_relations = _active_graph(records)
    cycle_nodes = _find_cycle(active_objects, active_relations)
    if cycle_nodes:
        errors.append("活动关系形成循环：" + "、".join(cycle_nodes))
    _require_design_traceability(active_objects, active_relations, errors)

    if errors:
        raise TraceabilityError("\n".join(errors))
    return ValidationResult(
        object_count=len(objects),
        relation_count=len(relations),
        warnings=tuple(warnings),
    )


def audit_records(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    objects, relations = _active_graph(records)
    semantic_outgoing, semantic_incoming = _semantic_adjacency(relations)

    orphan_requirements = sorted(
        object_id
        for object_id, record in objects.items()
        if record["object_type"] == "REQ" and not semantic_outgoing[object_id]
    )

    def reaches_type(object_id: str, object_type: str) -> bool:
        queue = deque(semantic_outgoing[object_id])
        visited: set[str] = set()
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            if objects.get(current, {}).get("object_type") == object_type:
                return True
            queue.extend(semantic_outgoing[current])
        return False

    unverified_requirements = sorted(
        object_id
        for object_id, record in objects.items()
        if record["object_type"] == "REQ" and not reaches_type(object_id, "TC")
    )

    def has_upstream_requirement(object_id: str) -> bool:
        queue = deque([object_id])
        visited: set[str] = set()
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            if (
                current in objects
                and objects[current]["object_type"] == "REQ"
                and current != object_id
            ):
                return True
            queue.extend(semantic_incoming[current])
        return False

    orphan_designs = sorted(
        object_id
        for object_id, record in objects.items()
        if record["object_type"] in DESIGN_TYPES
        and not has_upstream_requirement(object_id)
    )
    test_cases_without_targets = sorted(
        object_id
        for object_id, record in objects.items()
        if record["object_type"] == "TC"
        and not semantic_incoming[object_id]
    )
    return {
        "object_count": len(objects),
        "relation_count": len(relations),
        "counts_by_type": dict(
            sorted(
                (
                    object_type,
                    sum(
                        1
                        for record in objects.values()
                        if record["object_type"] == object_type
                    ),
                )
                for object_type in OBJECT_TYPES
            )
        ),
        "orphan_requirements": orphan_requirements,
        "orphan_designs": orphan_designs,
        "unverified_requirements": unverified_requirements,
        "test_cases_without_targets": test_cases_without_targets,
    }


def _related_ids(
    seed_ids: set[str],
    relations: Sequence[dict[str, Any]],
    depth: int,
) -> set[str]:
    selected = set(seed_ids)
    frontier = set(seed_ids)
    for _ in range(depth):
        next_frontier: set[str] = set()
        for relation in relations:
            if relation["from_id"] in frontier:
                next_frontier.add(relation["to_id"])
            if relation["to_id"] in frontier:
                next_frontier.add(relation["from_id"])
        next_frontier -= selected
        selected |= next_frontier
        frontier = next_frontier
        if not frontier:
            break
    return selected


def build_context(
    records: Sequence[dict[str, Any]],
    *,
    ids: Iterable[str] = (),
    object_types: Iterable[str] = (),
    document_code: str | None = None,
    source_path: str | None = None,
    query: str | None = None,
    stage: str | None = None,
    depth: int = 1,
) -> dict[str, Any]:
    objects, relations = _active_graph(records)
    requested_ids = set(ids)
    requested_types = set(object_types)
    if stage:
        if stage not in STAGE_TYPES:
            raise TraceabilityError(
                f"未知阶段 {stage}；可选值：{', '.join(sorted(STAGE_TYPES))}"
            )
        requested_types |= STAGE_TYPES[stage]
    query_folded = query.casefold() if query else None

    filters_used = bool(
        requested_ids
        or requested_types
        or document_code
        or source_path
        or query_folded
    )
    selected_ids: set[str] = set()
    for object_id, record in objects.items():
        source = record.get("source", {})
        searchable = " ".join(
            str(record.get(field, ""))
            for field in ("id", "name", "description")
        ) + " " + str(source.get("text", ""))
        if requested_ids and object_id not in requested_ids:
            continue
        if requested_types and record["object_type"] not in requested_types:
            continue
        if document_code and source.get("document_code") != document_code:
            continue
        if source_path and source.get("path") != source_path:
            continue
        if query_folded and query_folded not in searchable.casefold():
            continue
        selected_ids.add(object_id)

    if not filters_used:
        selected_ids = set(objects)
    elif selected_ids:
        selected_ids = _related_ids(selected_ids, relations, max(depth, 0))

    selected_objects = [
        objects[object_id] for object_id in sorted(selected_ids) if object_id in objects
    ]
    selected_relations = [
        relation
        for relation in relations
        if relation["from_id"] in selected_ids and relation["to_id"] in selected_ids
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "filters": {
            "ids": sorted(requested_ids),
            "object_types": sorted(requested_types),
            "document_code": document_code,
            "source_path": source_path,
            "query": query,
            "stage": stage,
            "depth": depth,
        },
        "objects": sort_records(selected_objects),
        "relations": sort_records(selected_relations),
    }


def _next_id(records: Sequence[dict[str, Any]], prefix: str, width: int) -> str:
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    highest = 0
    for record in records:
        match = pattern.fullmatch(str(record.get("id", "")))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}-{highest + 1:0{width}d}"


def _prefix_for_object(record: dict[str, Any]) -> str:
    object_type = record.get("object_type")
    if object_type == "REQ":
        category = record.get("category")
        if category not in REQUIREMENT_CATEGORIES:
            raise TraceabilityError(f"新增需求缺少有效 category：{category}")
        return f"REQ-{category}"
    if object_type not in OBJECT_TYPES:
        raise TraceabilityError(f"新增对象类型无效：{object_type}")
    return str(object_type)


def _validate_delta_gate(delta: dict[str, Any]) -> None:
    target_kind = delta.get("target_kind")
    validation = delta.get("validation")
    if target_kind not in {"word", "non_word"}:
        raise TraceabilityError("增量必须声明 target_kind：word 或 non_word")
    if not isinstance(validation, dict) or validation.get("content_validated") is not True:
        raise TraceabilityError("增量提交前必须确认 validation.content_validated=true")
    if target_kind == "word":
        if validation.get("word_structure_audit") is not True:
            raise TraceabilityError("Word 增量提交前必须通过结构审计")
        if validation.get("incremental_render_check") is not True:
            raise TraceabilityError("Word 增量提交前必须通过增量渲染检查")


def apply_delta_to_records(
    records: Sequence[dict[str, Any]],
    delta: dict[str, Any],
    *,
    now: str | None = None,
) -> list[dict[str, Any]]:
    _validate_delta_gate(delta)
    timestamp = now or utc_now()
    prospective = [dict(record) for record in records]
    objects_by_id = {
        record["id"]: record
        for record in prospective
        if record.get("record_type") == "object"
    }
    relations_by_id = {
        record["id"]: record
        for record in prospective
        if record.get("record_type") == "relation"
    }
    temp_ids: dict[str, str] = {}

    for new_object in delta.get("objects", []):
        if not isinstance(new_object, dict):
            raise TraceabilityError("delta.objects 的每一项必须是对象")
        if "id" in new_object:
            raise TraceabilityError("新增对象编号必须由工具分配，不得在 delta 中指定 id")
        temp_id = new_object.get("temp_id")
        if not isinstance(temp_id, str) or not temp_id.startswith("@"):
            raise TraceabilityError("新增对象必须提供以 @ 开头的 temp_id")
        if temp_id in temp_ids:
            raise TraceabilityError(f"重复临时编号：{temp_id}")
        prefix = _prefix_for_object(new_object)
        assigned_id = _next_id(prospective, prefix, 3)
        temp_ids[temp_id] = assigned_id
        record = {
            "record_type": "object",
            "schema_version": SCHEMA_VERSION,
            "id": assigned_id,
            "object_type": new_object["object_type"],
            "category": new_object.get("category"),
            "name": new_object.get("name"),
            "description": new_object.get("description", ""),
            "source": new_object.get("source"),
            "version": new_object.get("version", "1.0"),
            "baseline": new_object.get("baseline", "未建立"),
            "status": new_object.get("status", "active"),
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        prospective.append(record)
        objects_by_id[assigned_id] = record

    allowed_updates = {
        "name",
        "description",
        "source",
        "version",
        "baseline",
        "status",
    }
    for update in delta.get("updates", []):
        if not isinstance(update, dict):
            raise TraceabilityError("delta.updates 的每一项必须是对象")
        object_id = update.get("id")
        changes = update.get("set")
        if object_id not in objects_by_id:
            raise TraceabilityError(f"待更新对象不存在：{object_id}")
        if not isinstance(changes, dict) or not changes:
            raise TraceabilityError(f"对象 {object_id} 的 set 不能为空")
        forbidden = set(changes) - allowed_updates
        if forbidden:
            raise TraceabilityError(
                f"对象 {object_id} 不允许更新字段：{', '.join(sorted(forbidden))}"
            )
        objects_by_id[object_id].update(changes)
        objects_by_id[object_id]["updated_at"] = timestamp

    for new_relation in delta.get("relations", []):
        if not isinstance(new_relation, dict):
            raise TraceabilityError("delta.relations 的每一项必须是对象")
        if "id" in new_relation:
            raise TraceabilityError("新增关系编号必须由工具分配")
        from_id = temp_ids.get(new_relation.get("from_id"), new_relation.get("from_id"))
        to_id = temp_ids.get(new_relation.get("to_id"), new_relation.get("to_id"))
        relation_id = _next_id(prospective, "REL", 4)
        record = {
            "record_type": "relation",
            "schema_version": SCHEMA_VERSION,
            "id": relation_id,
            "relation_type": new_relation.get("relation_type"),
            "from_id": from_id,
            "to_id": to_id,
            "source": new_relation.get("source"),
            "status": new_relation.get("status", "active"),
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        prospective.append(record)
        relations_by_id[relation_id] = record

    for update in delta.get("relation_updates", []):
        relation_id = update.get("id") if isinstance(update, dict) else None
        changes = update.get("set") if isinstance(update, dict) else None
        if relation_id not in relations_by_id:
            raise TraceabilityError(f"待更新关系不存在：{relation_id}")
        if not isinstance(changes, dict) or set(changes) - {"status", "source"}:
            raise TraceabilityError(f"关系 {relation_id} 只允许更新 status 或 source")
        relations_by_id[relation_id].update(changes)
        relations_by_id[relation_id]["updated_at"] = timestamp

    return sort_records(prospective)


@contextmanager
def registry_lock(registry_path: Path) -> Iterator[None]:
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = registry_path.with_suffix(registry_path.suffix + ".lock")
    try:
        descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise TraceabilityError(f"追踪库正在由另一进程更新：{lock_path}") from exc
    try:
        os.write(descriptor, str(os.getpid()).encode("ascii"))
        os.close(descriptor)
        yield
    finally:
        if lock_path.exists():
            lock_path.unlink()


def _write_temp_text(target: Path, content: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=target.parent,
    )
    temp_path = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise
    return temp_path


def run_xlsx_export(
    registry_path: Path,
    output_path: Path,
    *,
    node_executable: str = "node",
    node_modules: str | None = None,
    preview_dir: Path | None = None,
    verify: bool = False,
) -> None:
    exporter = Path(__file__).with_name("export_xlsx.mjs")
    command = [
        node_executable,
        str(exporter),
        "--registry",
        str(registry_path),
        "--output",
        str(output_path),
        "--project-root",
        str(PROJECT_ROOT),
    ]
    if preview_dir is not None:
        command.extend(["--preview-dir", str(preview_dir)])
    if verify:
        command.append("--verify")
    environment = os.environ.copy()
    if node_modules:
        environment["NODE_PATH"] = node_modules
    try:
        completed = subprocess.run(
            command,
            check=False,
            text=True,
            capture_output=True,
            encoding="utf-8",
            env=environment,
        )
    except OSError as exc:
        raise TraceabilityError(f"无法启动 XLSX 导出器：{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        raise TraceabilityError(f"XLSX 导出失败：{detail}")
    if verify and completed.stdout:
        print(completed.stdout.rstrip())


def commit_delta(
    registry_path: Path,
    report_path: Path,
    delta: dict[str, Any],
    *,
    project_root: Path = PROJECT_ROOT,
    node_executable: str = "node",
    node_modules: str | None = None,
    exporter: Callable[[Path, Path], None] | None = None,
) -> ValidationResult:
    with registry_lock(registry_path):
        current = load_registry(registry_path)
        validate_records(current, project_root=project_root)
        prospective = apply_delta_to_records(current, delta)
        result = validate_records(prospective, project_root=project_root)
        temp_registry = _write_temp_text(registry_path, serialize_records(prospective))
        report_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_report_name = tempfile.mkstemp(
            prefix=f".{report_path.name}.",
            suffix=".xlsx",
            dir=report_path.parent,
        )
        os.close(descriptor)
        temp_report = Path(temp_report_name)
        try:
            if exporter is not None:
                exporter(temp_registry, temp_report)
            else:
                run_xlsx_export(
                    temp_registry,
                    temp_report,
                    node_executable=node_executable,
                    node_modules=node_modules,
                )
            if not temp_report.is_file() or temp_report.stat().st_size == 0:
                raise TraceabilityError("XLSX 导出器未生成有效文件")
            os.replace(temp_registry, registry_path)
            os.replace(temp_report, report_path)
        except Exception:
            if temp_registry.exists():
                temp_registry.unlink()
            if temp_report.exists():
                temp_report.unlink()
            raise
        return result
