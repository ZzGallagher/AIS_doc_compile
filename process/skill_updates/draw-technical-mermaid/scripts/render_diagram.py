#!/usr/bin/env python3
"""Generate restricted Mermaid source and a matching Word-ready PNG."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:
    raise SystemExit("Pillow is required. Install it with: python -m pip install Pillow") from exc


ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
SOFTWARE_ARCHITECTURE_TYPES = {"architecture", "software-architecture"}
HARDWARE_ARCHITECTURE_TYPE = "hardware-software-architecture"
UML_SEQUENCE_TYPE = "uml-sequence"
ARCHITECTURE_TYPES = SOFTWARE_ARCHITECTURE_TYPES | {HARDWARE_ARCHITECTURE_TYPE}
ALLOWED_TYPES = ARCHITECTURE_TYPES | {"flow", "dataflow", UML_SEQUENCE_TYPE}
ALLOWED_SHAPES = {"process", "rounded", "database", "decision", "terminal"}
ALLOWED_EDGE_KINDS = {"normal", "bidirectional", "none"}
ALLOWED_EDGE_STYLES = {"solid", "dashed"}
ALLOWED_RELATIONS = {
    "dependency",
    "power",
    "communication",
    "control",
    "rf",
    "test",
    "mechanical",
    "containment",
}
ALLOWED_PORT_SIDES = {"left", "right", "top", "bottom"}
ALLOWED_PARTICIPANT_KINDS = {"actor", "participant", "boundary", "control", "entity", "database"}
ALLOWED_SEQUENCE_MESSAGE_KINDS = {"sync", "async", "return"}
ALLOWED_SEQUENCE_EVENT_TYPES = {
    "message",
    "note",
    "fragment-start",
    "fragment-branch",
    "fragment-end",
}
ALLOWED_SEQUENCE_FRAGMENT_KINDS = {"alt", "opt", "loop", "par"}
NODE_LIMITS = {
    "architecture": 25,
    "software-architecture": 25,
    "hardware-software-architecture": 25,
    "flow": 10,
    "dataflow": 10,
}


class SpecError(ValueError):
    pass


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SpecError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise SpecError("The specification root must be a JSON object")
    return value


def load_theme(script_dir: Path) -> dict[str, Any]:
    theme_path = script_dir.parent / "assets" / "theme.json"
    return load_json(theme_path)


def is_compact_flow(spec: dict[str, Any]) -> bool:
    if spec.get("type") not in {"flow", "dataflow"} or spec.get("groups"):
        return False
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    if len(nodes) < 2 or len(edges) != len(nodes) - 1:
        return False
    incoming: dict[str, int] = defaultdict(int)
    outgoing: dict[str, int] = defaultdict(int)
    for edge in edges:
        outgoing[edge["from"]] += 1
        incoming[edge["to"]] += 1
    return all(incoming[node["id"]] <= 1 and outgoing[node["id"]] <= 1 for node in nodes)


def theme_for_spec(spec: dict[str, Any], theme: dict[str, Any]) -> dict[str, Any]:
    resolved = dict(theme)
    if is_compact_flow(spec):
        compact = theme.get("compact_flow", {})
        if isinstance(compact, dict):
            resolved.update(compact)
    return resolved


def split_endpoint(value: Any) -> tuple[str, str | None]:
    if not isinstance(value, str) or not value:
        raise SpecError("edge endpoint must be a non-empty string")
    node_id, separator, port_id = value.partition(".")
    if not ID_RE.match(node_id):
        raise SpecError(f"invalid node endpoint: {value}")
    if separator and (not port_id or not ID_RE.match(port_id)):
        raise SpecError(f"invalid port endpoint: {value}")
    return node_id, port_id if separator else None


def validate_sequence_spec(spec: dict[str, Any]) -> None:
    participants = spec.get("participants")
    events = spec.get("events")
    mirror_participants = spec.get("mirror_participants")
    if mirror_participants is not None and not isinstance(mirror_participants, bool):
        raise SpecError("uml-sequence mirror_participants must be boolean")
    if not isinstance(participants, list) or len(participants) < 2:
        raise SpecError("uml-sequence participants must contain at least two items")
    if len(participants) > 8:
        raise SpecError("uml-sequence diagrams allow at most 8 participants")
    if not isinstance(events, list) or not events:
        raise SpecError("uml-sequence events must be a non-empty array")
    if len(events) > 30:
        raise SpecError("uml-sequence diagrams allow at most 30 events")

    participant_ids: set[str] = set()
    for index, participant in enumerate(participants):
        if not isinstance(participant, dict):
            raise SpecError(f"participants[{index}] must be an object")
        participant_id = participant.get("id")
        label = participant.get("label")
        kind = participant.get("kind", "participant")
        if not isinstance(participant_id, str) or not ID_RE.match(participant_id):
            raise SpecError(f"participants[{index}].id must be an ASCII identifier")
        if participant_id in participant_ids:
            raise SpecError(f"duplicate participant id: {participant_id}")
        if not isinstance(label, str) or not label.strip() or len(normalize_label(label)) > 24:
            raise SpecError(f"participants[{index}].label must contain 1 to 24 characters")
        if kind not in ALLOWED_PARTICIPANT_KINDS:
            raise SpecError(f"participant {participant_id} has unsupported kind: {kind}")
        participant_ids.add(participant_id)

    fragment_stack: list[tuple[str, str]] = []
    fragment_ids: set[str] = set()
    activation_depth = {participant_id: 0 for participant_id in participant_ids}
    message_count = 0
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise SpecError(f"events[{index}] must be an object")
        event_type = event.get("type")
        if event_type not in ALLOWED_SEQUENCE_EVENT_TYPES:
            raise SpecError(f"events[{index}].type is unsupported")

        if event_type == "message":
            source = event.get("from")
            target = event.get("to")
            label = event.get("label")
            kind = event.get("kind", "sync")
            if source not in participant_ids or target not in participant_ids:
                raise SpecError(f"events[{index}] message references an unknown participant")
            if not isinstance(label, str) or not label.strip() or len(normalize_label(label)) > 40:
                raise SpecError(f"events[{index}].label must contain 1 to 40 characters")
            if kind not in ALLOWED_SEQUENCE_MESSAGE_KINDS:
                raise SpecError(f"events[{index}].kind is unsupported")
            for flag in ("activate", "deactivate"):
                if not isinstance(event.get(flag, False), bool):
                    raise SpecError(f"events[{index}].{flag} must be boolean")
            if event.get("deactivate", False):
                if activation_depth[source] == 0:
                    raise SpecError(f"events[{index}] deactivates inactive participant {source}")
                activation_depth[source] -= 1
            if event.get("activate", False):
                activation_depth[target] += 1
            message_count += 1
            continue

        if event_type == "note":
            over = event.get("over")
            label = event.get("label")
            if (
                not isinstance(over, list)
                or not 1 <= len(over) <= 2
                or any(participant_id not in participant_ids for participant_id in over)
            ):
                raise SpecError(f"events[{index}].over must contain one or two participant ids")
            if not isinstance(label, str) or not label.strip() or len(normalize_label(label)) > 60:
                raise SpecError(f"events[{index}].label must contain 1 to 60 characters")
            continue

        fragment_id = event.get("id")
        if not isinstance(fragment_id, str) or not ID_RE.match(fragment_id):
            raise SpecError(f"events[{index}].id must be an ASCII identifier")
        label = event.get("label", "")
        if not isinstance(label, str) or len(normalize_label(label)) > 40:
            raise SpecError(f"events[{index}].label must contain at most 40 characters")
        if event_type == "fragment-start":
            kind = event.get("kind")
            if kind not in ALLOWED_SEQUENCE_FRAGMENT_KINDS:
                raise SpecError(f"events[{index}].kind is unsupported")
            if fragment_id in fragment_ids:
                raise SpecError(f"duplicate sequence fragment id: {fragment_id}")
            if len(fragment_stack) >= 2:
                raise SpecError("uml-sequence fragments allow at most two nesting levels")
            fragment_ids.add(fragment_id)
            fragment_stack.append((fragment_id, kind))
        elif event_type == "fragment-branch":
            if not fragment_stack or fragment_stack[-1][0] != fragment_id:
                raise SpecError(f"events[{index}] branch must reference the open fragment")
            if fragment_stack[-1][1] not in {"alt", "par"}:
                raise SpecError(f"events[{index}] branch is only valid inside alt or par")
            if not label.strip():
                raise SpecError(f"events[{index}] branch label must be non-empty")
        else:
            if not fragment_stack or fragment_stack[-1][0] != fragment_id:
                raise SpecError(f"events[{index}] end must close the innermost fragment")
            fragment_stack.pop()

    if message_count == 0:
        raise SpecError("uml-sequence must contain at least one message")
    if message_count > 24:
        raise SpecError("uml-sequence diagrams allow at most 24 messages")
    if fragment_stack:
        raise SpecError(f"unclosed sequence fragment: {fragment_stack[-1][0]}")
    unclosed = [participant_id for participant_id, depth in activation_depth.items() if depth]
    if unclosed:
        raise SpecError(f"unclosed participant activation: {', '.join(sorted(unclosed))}")


def validate_spec(spec: dict[str, Any]) -> None:
    diagram_type = spec.get("type")
    if diagram_type not in ALLOWED_TYPES:
        raise SpecError(f"type must be one of: {', '.join(sorted(ALLOWED_TYPES))}")
    default_direction = (
        "FREE"
        if diagram_type == HARDWARE_ARCHITECTURE_TYPE
        else "LR"
        if diagram_type == UML_SEQUENCE_TYPE
        else "TB"
    )
    direction = spec.get("direction", default_direction)
    if diagram_type == HARDWARE_ARCHITECTURE_TYPE:
        if direction not in {"FREE", "TB"}:
            raise SpecError("hardware-software-architecture direction must be FREE or TB")
        canvas = spec.get("canvas", {})
        if not isinstance(canvas, dict):
            raise SpecError("hardware-software-architecture canvas must be an object")
        for key in ("width", "height"):
            value = canvas.get(key)
            if value is not None and (not isinstance(value, (int, float)) or value <= 0):
                raise SpecError(f"canvas.{key} must be a positive number")
    elif diagram_type == UML_SEQUENCE_TYPE:
        if direction != "LR":
            raise SpecError("uml-sequence direction is fixed to LR")
    elif direction != "TB":
        raise SpecError("direction is fixed to TB for this diagram type")

    name = spec.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SpecError("name must be a non-empty string")

    if diagram_type == UML_SEQUENCE_TYPE:
        validate_sequence_spec(spec)
        return

    nodes = spec.get("nodes")
    edges = spec.get("edges")
    groups = spec.get("groups", [])
    if not isinstance(nodes, list) or not nodes:
        raise SpecError("nodes must be a non-empty array")
    if not isinstance(edges, list):
        raise SpecError("edges must be an array")
    if not isinstance(groups, list):
        raise SpecError("groups must be an array")

    limit = NODE_LIMITS[diagram_type]
    if len(nodes) > limit:
        raise SpecError(f"{diagram_type} diagrams allow at most {limit} nodes; received {len(nodes)}")
    if diagram_type in SOFTWARE_ARCHITECTURE_TYPES and len(groups) > 8:
        raise SpecError("software architecture diagrams allow at most 8 groups")
    if diagram_type == HARDWARE_ARCHITECTURE_TYPE and len(groups) > 10:
        raise SpecError("hardware-software architecture diagrams allow at most 10 groups")
    edge_limit = max(24, len(nodes) * 3) if diagram_type in {"flow", "dataflow"} else max(60, len(nodes) * 5)
    if len(edges) > edge_limit:
        raise SpecError("too many edges for the simple-diagram profile")

    group_ids: set[str] = set()
    for index, group in enumerate(groups):
        if not isinstance(group, dict):
            raise SpecError(f"groups[{index}] must be an object")
        group_id = group.get("id")
        label = group.get("label")
        if not isinstance(group_id, str) or not ID_RE.match(group_id):
            raise SpecError(f"groups[{index}].id must be an ASCII identifier")
        if group_id in group_ids:
            raise SpecError(f"duplicate group id: {group_id}")
        if not isinstance(label, str) or not label.strip():
            raise SpecError(f"groups[{index}].label must be non-empty")
        group_ids.add(group_id)

    group_by_id = {group["id"]: group for group in groups}
    for index, group in enumerate(groups):
        parent = group.get("parent")
        if parent is not None:
            if diagram_type != HARDWARE_ARCHITECTURE_TYPE:
                raise SpecError("nested groups are only supported for hardware-software architecture")
            if parent not in group_ids or parent == group["id"]:
                raise SpecError(f"groups[{index}].parent must reference another group")
        if diagram_type == HARDWARE_ARCHITECTURE_TYPE:
            for key in ("x", "y", "width", "height"):
                value = group.get(key)
                if not isinstance(value, (int, float)):
                    raise SpecError(f"groups[{index}].{key} is required and must be numeric")
                if key in {"x", "y"} and value < 0:
                    raise SpecError(f"groups[{index}].{key} must be non-negative")
                if key in {"width", "height"} and value <= 0:
                    raise SpecError(f"groups[{index}].{key} must be positive")
            layout = group.get("layout", "freeform")
            if layout != "freeform":
                raise SpecError(f"groups[{index}].layout must be freeform")

    for group_id in group_ids:
        visited: set[str] = set()
        current: str | None = group_id
        while current is not None:
            if current in visited:
                raise SpecError(f"group parent cycle detected at {group_id}")
            visited.add(current)
            current = group_by_id[current].get("parent")

    node_ids: set[str] = set()
    ports_by_node: dict[str, set[str]] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise SpecError(f"nodes[{index}] must be an object")
        node_id = node.get("id")
        label = node.get("label")
        shape = node.get("shape", "process")
        if not isinstance(node_id, str) or not ID_RE.match(node_id):
            raise SpecError(f"nodes[{index}].id must be an ASCII identifier")
        if node_id in node_ids:
            raise SpecError(f"duplicate node id: {node_id}")
        if not isinstance(label, str) or not label.strip():
            raise SpecError(f"nodes[{index}].label must be non-empty")
        details = node.get("details", "")
        if not isinstance(details, str):
            raise SpecError(f"nodes[{index}].details must be a string")
        compact_label = re.sub(r"\s+|<br\s*/?>", "", label, flags=re.I)
        if len(compact_label) > 40:
            raise SpecError(f"node {node_id} label exceeds 40 characters")
        if len(re.sub(r"\s+|<br\s*/?>", "", details, flags=re.I)) > 60:
            raise SpecError(f"node {node_id} details exceeds 60 characters")
        if shape not in ALLOWED_SHAPES:
            raise SpecError(f"node {node_id} has unsupported shape: {shape}")
        group_id = node.get("group")
        if group_id is not None and group_id not in group_ids:
            raise SpecError(f"node {node_id} references unknown group: {group_id}")
        rank = node.get("rank")
        if rank is not None and (not isinstance(rank, int) or rank < 0 or rank > 9):
            raise SpecError(f"node {node_id} rank must be an integer from 0 to 9")
        row = node.get("row")
        column = node.get("column")
        if row is not None and (not isinstance(row, int) or row < 0 or row > 19):
            raise SpecError(f"node {node_id} row must be an integer from 0 to 19")
        if column is not None and (not isinstance(column, int) or column < 0 or column > 19):
            raise SpecError(f"node {node_id} column must be an integer from 0 to 19")
        inferred = node.get("inferred", False)
        if not isinstance(inferred, bool):
            raise SpecError(f"node {node_id} inferred must be boolean")
        if diagram_type == HARDWARE_ARCHITECTURE_TYPE:
            for key in ("x", "y"):
                if not isinstance(node.get(key), (int, float)) or node[key] < 0:
                    raise SpecError(f"node {node_id} {key} is required and must be a non-negative number")
            for key in ("width", "height"):
                value = node.get(key)
                if value is not None and (not isinstance(value, (int, float)) or value <= 0):
                    raise SpecError(f"node {node_id} {key} must be a positive number")
        ports = node.get("ports", [])
        if not isinstance(ports, list):
            raise SpecError(f"node {node_id} ports must be an array")
        port_ids: set[str] = set()
        for port_index, port in enumerate(ports):
            if not isinstance(port, dict):
                raise SpecError(f"node {node_id} ports[{port_index}] must be an object")
            port_id = port.get("id")
            if not isinstance(port_id, str) or not ID_RE.match(port_id):
                raise SpecError(f"node {node_id} has an invalid port id")
            if port_id in port_ids:
                raise SpecError(f"node {node_id} has duplicate port: {port_id}")
            side = port.get("side")
            if side not in ALLOWED_PORT_SIDES:
                raise SpecError(f"node {node_id} port {port_id} has invalid side")
            offset = port.get("offset", 0.5)
            if not isinstance(offset, (int, float)) or not 0 <= offset <= 1:
                raise SpecError(f"node {node_id} port {port_id} offset must be from 0 to 1")
            port_ids.add(port_id)
        ports_by_node[node_id] = port_ids
        node_ids.add(node_id)

    if diagram_type in SOFTWARE_ARCHITECTURE_TYPES and groups and any(node.get("group") is None for node in nodes):
        raise SpecError("when groups are present, every node must belong to a group")

    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise SpecError(f"edges[{index}] must be an object")
        source, source_port = split_endpoint(edge.get("from"))
        target, target_port = split_endpoint(edge.get("to"))
        if source not in node_ids or target not in node_ids:
            raise SpecError(f"edges[{index}] references an unknown node")
        if source == target:
            raise SpecError(f"self-loop is not allowed in the simple profile: {source}")
        if source_port is not None and source_port not in ports_by_node[source]:
            raise SpecError(f"edges[{index}] references unknown port: {source}.{source_port}")
        if target_port is not None and target_port not in ports_by_node[target]:
            raise SpecError(f"edges[{index}] references unknown port: {target}.{target_port}")
        if diagram_type != HARDWARE_ARCHITECTURE_TYPE and (source_port is not None or target_port is not None):
            raise SpecError("port endpoints are only supported for hardware-software architecture")
        kind = edge.get("kind", "normal")
        if kind not in ALLOWED_EDGE_KINDS:
            raise SpecError(f"edges[{index}].kind is unsupported")
        if diagram_type in {"flow", "dataflow"} and kind == "none":
            raise SpecError("flow/dataflow edges cannot use kind none")
        label = edge.get("label", "")
        label_limit = 12 if diagram_type in {"flow", "dataflow"} else 32
        if not isinstance(label, str) or len(label) > label_limit:
            raise SpecError(f"edges[{index}].label must be a string of at most {label_limit} characters")
        style = edge.get("style", "solid")
        if style not in ALLOWED_EDGE_STYLES:
            raise SpecError(f"edges[{index}].style must be solid or dashed")
        relation = edge.get("relation")
        if relation is not None and relation not in ALLOWED_RELATIONS:
            raise SpecError(f"edges[{index}].relation is unsupported")
        points = edge.get("points", [])
        if points:
            if diagram_type != HARDWARE_ARCHITECTURE_TYPE:
                raise SpecError("explicit edge points are only supported for hardware-software architecture")
            if not isinstance(points, list) or len(points) > 12:
                raise SpecError(f"edges[{index}].points must be an array with at most 12 points")
            for point_index, point in enumerate(points):
                if (
                    not isinstance(point, dict)
                    or not isinstance(point.get("x"), (int, float))
                    or not isinstance(point.get("y"), (int, float))
                ):
                    raise SpecError(f"edges[{index}].points[{point_index}] must contain numeric x and y")

    layer_edges = spec.get("layer_edges", [])
    if not isinstance(layer_edges, list):
        raise SpecError("layer_edges must be an array")
    if layer_edges and diagram_type not in SOFTWARE_ARCHITECTURE_TYPES:
        raise SpecError("layer_edges are only supported for software architecture")
    for index, edge in enumerate(layer_edges):
        if not isinstance(edge, dict):
            raise SpecError(f"layer_edges[{index}] must be an object")
        source = edge.get("from")
        target = edge.get("to")
        if source not in group_ids or target not in group_ids or source == target:
            raise SpecError(f"layer_edges[{index}] must reference two different groups")
        if edge.get("kind", "normal") not in ALLOWED_EDGE_KINDS:
            raise SpecError(f"layer_edges[{index}].kind is unsupported")
        if edge.get("style", "solid") not in ALLOWED_EDGE_STYLES:
            raise SpecError(f"layer_edges[{index}].style must be solid or dashed")
        label = edge.get("label", "")
        if not isinstance(label, str) or len(label) > 20:
            raise SpecError(f"layer_edges[{index}].label must be at most 20 characters")

    if diagram_type in {"flow", "dataflow"} and len(nodes) > 1:
        adjacency: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
        for edge in edges:
            source, _ = split_endpoint(edge["from"])
            target, _ = split_endpoint(edge["to"])
            adjacency[source].add(target)
            adjacency[target].add(source)
        seen = set()
        queue = deque([nodes[0]["id"]])
        while queue:
            current = queue.popleft()
            if current in seen:
                continue
            seen.add(current)
            queue.extend(adjacency[current] - seen)
        if seen != node_ids:
            missing = ", ".join(sorted(node_ids - seen))
            raise SpecError(f"flow/dataflow must be connected; isolated nodes: {missing}")


def label_for_mermaid(label: str) -> str:
    normalized = re.sub(r"<br\s*/?>", "\n", label, flags=re.I)
    normalized = normalized.replace("\\n", "\n")
    normalized = (
        normalized.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return normalized.replace("\n", "<br/>")


def node_display_label(node: dict[str, Any], mark_inferred: bool = False) -> str:
    label = normalize_label(node["label"])
    details = normalize_label(node.get("details", ""))
    if mark_inferred and node.get("inferred", False):
        label = f"{normalize_label(node['label'])}（可选补全）"
    return f"{label}\n{details}" if details else label


def mermaid_node(node: dict[str, Any]) -> str:
    node_id = node["id"]
    label = label_for_mermaid(node_display_label(node, mark_inferred=True))
    shape = node.get("shape", "process")
    forms = {
        "process": f'{node_id}["{label}"]',
        "rounded": f'{node_id}("{label}")',
        "database": f'{node_id}[("{label}")]',
        "decision": f'{node_id}{{"{label}"}}',
        "terminal": f'{node_id}(["{label}"])',
    }
    return forms[shape]


def mermaid_arrow(edge: dict[str, Any]) -> str:
    kind = edge.get("kind", "normal")
    style = edge.get("style", "solid")
    if kind == "none":
        return "-.-" if style == "dashed" else "---"
    if kind == "bidirectional":
        return "<-.->" if style == "dashed" else "<-->"
    return "-.->" if style == "dashed" else "-->"


def mirror_sequence_participants(spec: dict[str, Any], theme: dict[str, Any]) -> bool:
    return bool(
        spec.get(
            "mirror_participants",
            theme.get("sequence_mirror_participants", True),
        )
    )


def generate_sequence_mermaid(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    participant_fill = theme.get("sequence_participant_fill", theme["node_fill"])
    participant_border = theme.get("sequence_participant_border", theme["node_border"])
    lifeline_color = theme.get("sequence_lifeline", theme["line"])
    message_color = theme.get("sequence_message", theme["line"])
    fragment_border = theme.get("sequence_fragment_border", theme["group_border"])
    note_fill = theme.get("sequence_note_fill", theme["group_fill"])
    mirror_participants = mirror_sequence_participants(spec, theme)
    init = {
        "theme": "base",
        "sequence": {
            "diagramMarginX": 30,
            "diagramMarginY": 20,
            "actorMargin": 60,
            "messageMargin": 32,
            "noteMargin": 12,
            "mirrorActors": mirror_participants,
        },
        "themeVariables": {
            "fontFamily": theme["font_family"],
            "fontSize": f'{theme.get("sequence_message_font_size", theme["font_size"])}px',
            "actorBkg": participant_fill,
            "actorBorder": participant_border,
            "actorTextColor": theme["text"],
            "actorLineColor": lifeline_color,
            "signalColor": message_color,
            "signalTextColor": theme["text"],
            "labelBoxBkgColor": theme["background"],
            "labelBoxBorderColor": fragment_border,
            "labelTextColor": theme["text"],
            "noteBkgColor": note_fill,
            "noteBorderColor": fragment_border,
            "noteTextColor": theme["text"],
            "activationBkgColor": participant_fill,
            "activationBorderColor": participant_border,
        },
    }
    lines = [
        f"%%{{init: {json.dumps(init, ensure_ascii=False, separators=(',', ':'))}}}%%",
        "sequenceDiagram",
    ]
    for participant in spec["participants"]:
        keyword = "actor" if participant.get("kind", "participant") == "actor" else "participant"
        lines.append(f'    {keyword} {participant["id"]} as {label_for_mermaid(participant["label"])}')

    fragment_stack: list[tuple[str, str]] = []
    arrows = {"sync": "->>", "async": "-)", "return": "-->>"}
    for event in spec["events"]:
        event_type = event["type"]
        if event_type == "message":
            arrow = arrows[event.get("kind", "sync")]
            marker = "+" if event.get("activate", False) else "-" if event.get("deactivate", False) else ""
            label = label_for_mermaid(event["label"])
            lines.append(f'    {event["from"]}{arrow}{marker}{event["to"]}: {label}')
        elif event_type == "note":
            over = ",".join(event["over"])
            lines.append(f'    Note over {over}: {label_for_mermaid(event["label"])}')
        elif event_type == "fragment-start":
            fragment_stack.append((event["id"], event["kind"]))
            condition = sequence_condition_label(event.get("label", ""))
            lines.append(f'    {event["kind"]} {label_for_mermaid(condition)}'.rstrip())
        elif event_type == "fragment-branch":
            keyword = "and" if fragment_stack[-1][1] == "par" else "else"
            lines.append(f'    {keyword} {label_for_mermaid(sequence_condition_label(event["label"]))}')
        else:
            fragment_stack.pop()
            lines.append("    end")
    return "\n".join(lines) + "\n"


def generate_mermaid(spec: dict[str, Any], theme: dict[str, Any]) -> str:
    if spec.get("type") == UML_SEQUENCE_TYPE:
        return generate_sequence_mermaid(spec, theme)
    init = {
        "theme": "base",
        "flowchart": {
            "curve": "linear",
            "htmlLabels": True,
            "nodeSpacing": int(theme.get("mermaid_node_spacing", 42)),
            "rankSpacing": int(theme.get("mermaid_rank_spacing", 60)),
        },
        "themeVariables": {
            "fontFamily": theme["font_family"],
            "fontSize": f'{theme["font_size"]}px',
            "primaryColor": theme["node_fill"],
            "primaryBorderColor": theme["node_border"],
            "primaryTextColor": theme["text"],
            "lineColor": theme["line"],
            "clusterBkg": theme["group_fill"],
            "clusterBorder": theme["group_border"],
            "tertiaryColor": theme["group_fill"],
        },
    }
    lines = [f"%%{{init: {json.dumps(init, ensure_ascii=False, separators=(',', ':'))}}}%%", "flowchart TB"]
    nodes_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    ungrouped_nodes: list[dict[str, Any]] = []
    for node in spec["nodes"]:
        if node.get("group"):
            nodes_by_group[node["group"]].append(node)
        else:
            ungrouped_nodes.append(node)

    if spec.get("groups"):
        groups = sorted(spec["groups"], key=lambda group: (group.get("order", 999), group["id"]))
        groups_by_parent: dict[str | None, list[dict[str, Any]]] = defaultdict(list)
        for group in groups:
            groups_by_parent[group.get("parent")].append(group)

        def emit_group(group: dict[str, Any], indent: int) -> None:
            prefix = " " * indent
            lines.append(f'{prefix}subgraph {group["id"]}["{label_for_mermaid(group["label"])}"]')
            group_direction = "LR" if spec["type"] in SOFTWARE_ARCHITECTURE_TYPES else "TB"
            lines.append(f"{prefix}    direction {group_direction}")
            for child in groups_by_parent.get(group["id"], []):
                emit_group(child, indent + 4)
            for node in nodes_by_group[group["id"]]:
                lines.append(f"{prefix}    {mermaid_node(node)}")
            lines.append(f"{prefix}end")

        for group in groups_by_parent.get(None, []):
            emit_group(group, 4)
        for node in ungrouped_nodes:
            lines.append(f"    {mermaid_node(node)}")
    else:
        for node in spec["nodes"]:
            lines.append(f"    {mermaid_node(node)}")

    for edge in spec["edges"]:
        arrow = mermaid_arrow(edge)
        label = label_for_mermaid(edge.get("label", ""))
        source, _ = split_endpoint(edge["from"])
        target, _ = split_endpoint(edge["to"])
        if label:
            lines.append(f'    {source} {arrow}|"{label}"| {target}')
        else:
            lines.append(f"    {source} {arrow} {target}")

    for edge in spec.get("layer_edges", []):
        arrow = mermaid_arrow(edge)
        label = label_for_mermaid(edge.get("label", ""))
        if label:
            lines.append(f'    {edge["from"]} {arrow}|"{label}"| {edge["to"]}')
        else:
            lines.append(f'    {edge["from"]} {arrow} {edge["to"]}')

    lines.extend(
        [
            f'    classDef process fill:{theme["node_fill"]},stroke:{theme["node_border"]},color:{theme["text"]},stroke-width:1.5px;',
            f'    classDef rounded fill:{theme["node_fill"]},stroke:{theme["node_border"]},color:{theme["text"]},stroke-width:1.5px;',
            f'    classDef database fill:{theme["node_fill"]},stroke:{theme["node_border"]},color:{theme["text"]},stroke-width:1.5px;',
            f'    classDef decision fill:{theme["node_fill"]},stroke:{theme["node_border"]},color:{theme["text"]},stroke-width:1.5px;',
            f'    classDef terminal fill:{theme["node_fill"]},stroke:{theme["node_border"]},color:{theme["text"]},stroke-width:1.5px;',
        ]
    )
    by_shape: dict[str, list[str]] = defaultdict(list)
    for node in spec["nodes"]:
        by_shape[node.get("shape", "process")].append(node["id"])
    for shape, ids in by_shape.items():
        lines.append(f'    class {",".join(ids)} {shape};')
    inferred_ids = [node["id"] for node in spec["nodes"] if node.get("inferred", False)]
    if inferred_ids:
        lines.append(
            f'    classDef inferred fill:{theme["node_fill"]},stroke:{theme["node_border"]},'
            f'color:{theme["text"]},stroke-width:1.5px,stroke-dasharray:5 5;'
        )
        lines.append(f'    class {",".join(inferred_ids)} inferred;')
    return "\n".join(lines) + "\n"


def resolve_font(theme: dict[str, Any], override: str | None) -> Path | None:
    candidates: Iterable[str] = [override] if override else theme.get("font_candidates", [])
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


def load_font(path: Path | None, size: int) -> ImageFont.ImageFont:
    if path:
        return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default(size=size)


def normalize_label(label: str) -> str:
    return re.sub(r"<br\s*/?>", "\n", label, flags=re.I).replace("\\n", "\n")


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    paragraphs = normalize_label(text).splitlines() or [""]
    lines: list[str] = []
    for paragraph in paragraphs:
        if not paragraph:
            lines.append("")
            continue
        current = ""
        for char in paragraph:
            candidate = current + char
            box = draw.textbbox((0, 0), candidate, font=font)
            if current and box[2] - box[0] > max_width:
                lines.append(current)
                current = char
            else:
                current = candidate
        if current:
            lines.append(current)
    return lines


def auto_ranks(
    node_ids: list[str],
    edges: list[dict[str, Any]],
    nodes_by_id: dict[str, dict[str, Any]],
) -> dict[str, int]:
    explicit = {
        node_id: (
            nodes_by_id[node_id].get("row")
            if nodes_by_id[node_id].get("row") is not None
            else nodes_by_id[node_id].get("rank")
        )
        for node_id in node_ids
    }
    if all(value is not None for value in explicit.values()):
        return {node_id: int(explicit[node_id]) for node_id in node_ids}

    node_set = set(node_ids)
    outgoing: dict[str, list[str]] = {node_id: [] for node_id in node_ids}
    indegree = {node_id: 0 for node_id in node_ids}
    for edge in edges:
        if edge.get("kind", "normal") == "bidirectional":
            continue
        source, target = edge["from"], edge["to"]
        if source in node_set and target in node_set:
            outgoing[source].append(target)
            indegree[target] += 1

    queue = deque(node_id for node_id in node_ids if indegree[node_id] == 0)
    ranks = {node_id: 0 for node_id in node_ids}
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        visited.add(current)
        for target in outgoing[current]:
            ranks[target] = max(ranks[target], ranks[current] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    fallback_rank = max(ranks.values(), default=0)
    for index, node_id in enumerate(node_ids):
        if node_id not in visited:
            ranks[node_id] = fallback_rank + index
        if explicit[node_id] is not None:
            ranks[node_id] = int(explicit[node_id])

    if len(set(ranks.values())) == 1 and len(node_ids) > 5:
        for index, node_id in enumerate(node_ids):
            ranks[node_id] = index // 5
    return ranks


def label_line_count(label: str, estimate_chars: int = 13) -> int:
    parts = normalize_label(label).splitlines() or [label]
    return max(1, sum(max(1, math.ceil(len(part) / estimate_chars)) for part in parts))


def layout_rows(
    node_ids: list[str],
    ranks: dict[str, int],
    nodes_by_id: dict[str, dict[str, Any]],
    theme: dict[str, Any],
) -> tuple[int, int, dict[str, tuple[int, int, int, int]]]:
    node_w = int(theme["node_width"])
    min_h = int(theme["node_min_height"])
    hgap = int(theme["horizontal_gap"])
    vgap = int(theme["vertical_gap"])
    max_columns = int(theme["max_columns"])

    rank_map: dict[int, list[str]] = defaultdict(list)
    for node_id in node_ids:
        rank_map[ranks[node_id]].append(node_id)

    rows: list[list[str]] = []
    for rank in sorted(rank_map):
        values = sorted(
            rank_map[rank],
            key=lambda node_id: (
                nodes_by_id[node_id].get("column", 999),
                node_ids.index(node_id),
            ),
        )
        for start in range(0, len(values), max_columns):
            rows.append(values[start : start + max_columns])

    row_heights: list[int] = []
    row_widths: list[int] = []
    node_heights: dict[str, int] = {}
    estimate_chars = max(6, (node_w - 24) // max(1, int(theme["font_size"])))
    for row in rows:
        for node_id in row:
            lines = label_line_count(node_display_label(nodes_by_id[node_id]), estimate_chars)
            node_heights[node_id] = max(min_h, 40 + lines * 24)
        row_heights.append(max(node_heights[node_id] for node_id in row))
        row_widths.append(len(row) * node_w + max(0, len(row) - 1) * hgap)

    width = max(row_widths, default=node_w)
    height = sum(row_heights) + max(0, len(rows) - 1) * vgap
    positions: dict[str, tuple[int, int, int, int]] = {}
    y = 0
    for row, row_h, row_w in zip(rows, row_heights, row_widths):
        x = (width - row_w) // 2
        for node_id in row:
            node_h = node_heights[node_id]
            positions[node_id] = (x, y + (row_h - node_h) // 2, node_w, node_h)
            x += node_w + hgap
        y += row_h + vgap
    return width, height, positions


def compute_hardware_layout(
    spec: dict[str, Any],
    theme: dict[str, Any],
) -> tuple[
    int,
    int,
    dict[str, tuple[int, int, int, int]],
    list[tuple[int, int, int, int, str, str]],
]:
    default_w = int(theme["node_width"])
    default_h = int(theme["node_min_height"])
    margin = int(theme["canvas_margin"])
    positions: dict[str, tuple[int, int, int, int]] = {}
    for node in spec["nodes"]:
        width = int(node.get("width", default_w))
        details = node_display_label(node)
        estimated_h = max(default_h, 40 + label_line_count(details, 14) * 24)
        height = int(node.get("height", estimated_h))
        positions[node["id"]] = (int(node["x"]), int(node["y"]), width, height)

    groups_by_id = {group["id"]: group for group in spec.get("groups", [])}

    def depth(group: dict[str, Any]) -> int:
        value = 0
        parent = group.get("parent")
        while parent is not None:
            value += 1
            parent = groups_by_id[parent].get("parent")
        return value

    ordered_groups = sorted(
        spec.get("groups", []),
        key=lambda group: (depth(group), group.get("order", 999), group["id"]),
    )
    group_boxes = [
        (
            int(group["x"]),
            int(group["y"]),
            int(group["width"]),
            int(group["height"]),
            group["id"],
            group["label"],
        )
        for group in ordered_groups
    ]

    maximum_x = max(
        [x + w for x, _, w, _ in positions.values()]
        + [x + w for x, _, w, _, _, _ in group_boxes]
        + [600]
    )
    maximum_y = max(
        [y + h for _, y, _, h in positions.values()]
        + [y + h for _, y, _, h, _, _ in group_boxes]
        + [400]
    )
    canvas = spec.get("canvas", {})
    canvas_w = max(int(canvas.get("width", maximum_x + margin)), maximum_x + margin)
    canvas_h = max(int(canvas.get("height", maximum_y + margin)), maximum_y + margin)
    return canvas_w, canvas_h, positions, group_boxes


def compute_layout(
    spec: dict[str, Any],
    theme: dict[str, Any],
) -> tuple[
    int,
    int,
    dict[str, tuple[int, int, int, int]],
    list[tuple[int, int, int, int, str, str]],
]:
    if spec.get("type") == HARDWARE_ARCHITECTURE_TYPE:
        return compute_hardware_layout(spec, theme)

    nodes_by_id = {node["id"]: node for node in spec["nodes"]}
    margin = int(theme["canvas_margin"])
    group_pad_x = int(theme["group_padding_x"])
    group_pad_y = int(theme["group_padding_y"])
    group_title_h = int(theme["group_title_height"])
    group_gap = int(theme["group_gap"])

    if not spec.get("groups"):
        node_ids = [node["id"] for node in spec["nodes"]]
        ranks = auto_ranks(node_ids, spec["edges"], nodes_by_id)
        content_w, content_h, relative = layout_rows(node_ids, ranks, nodes_by_id, theme)
        canvas_w = max(600, content_w + margin * 2)
        canvas_h = content_h + margin * 2
        dx = (canvas_w - content_w) // 2
        positions = {
            node_id: (x + dx, y + margin, w, h)
            for node_id, (x, y, w, h) in relative.items()
        }
        return canvas_w, canvas_h, positions, []

    groups = sorted(spec["groups"], key=lambda group: (group.get("order", 999), group["id"]))
    node_ids_by_group: dict[str, list[str]] = defaultdict(list)
    for node in spec["nodes"]:
        node_ids_by_group[node["group"]].append(node["id"])

    group_layouts: list[tuple[dict[str, Any], int, int, dict[str, tuple[int, int, int, int]]]] = []
    max_group_w = 700
    for group in groups:
        node_ids = node_ids_by_group[group["id"]]
        ranks = auto_ranks(node_ids, spec["edges"], nodes_by_id)
        content_w, content_h, relative = layout_rows(node_ids, ranks, nodes_by_id, theme)
        group_w = max(700, content_w + group_pad_x * 2)
        group_h = group_title_h + group_pad_y + content_h + group_pad_y
        group_layouts.append((group, group_w, group_h, relative))
        max_group_w = max(max_group_w, group_w)

    canvas_w = max_group_w + margin * 2
    canvas_h = margin * 2 + sum(item[2] for item in group_layouts) + group_gap * (len(group_layouts) - 1)
    positions: dict[str, tuple[int, int, int, int]] = {}
    group_boxes: list[tuple[int, int, int, int, str, str]] = []
    y = margin
    for group, group_w, group_h, relative in group_layouts:
        gx = (canvas_w - group_w) // 2
        group_boxes.append((gx, y, group_w, group_h, group["id"], group["label"]))
        node_ids = node_ids_by_group[group["id"]]
        if relative:
            content_left = min(value[0] for value in relative.values())
            content_right = max(value[0] + value[2] for value in relative.values())
            content_w = content_right - content_left
        else:
            content_left, content_w = 0, 0
        dx = gx + (group_w - content_w) // 2 - content_left
        dy = y + group_title_h + group_pad_y
        for node_id in node_ids:
            x, ry, w, h = relative[node_id]
            positions[node_id] = (x + dx, ry + dy, w, h)
        y += group_h + group_gap
    return canvas_w, canvas_h, positions, group_boxes


def compute_sequence_layout(
    spec: dict[str, Any],
    theme: dict[str, Any],
) -> tuple[
    int,
    int,
    dict[str, tuple[int, int, int, int]],
    dict[str, int],
    list[int],
]:
    margin = int(theme.get("sequence_canvas_margin", 42))
    participant_w = int(theme.get("sequence_participant_width", 170))
    participant_h = int(theme.get("sequence_participant_height", 76))
    horizontal_gap = int(theme.get("sequence_horizontal_gap", 70))
    event_gap = int(theme.get("sequence_event_gap", 68))
    top = margin
    content_w = len(spec["participants"]) * participant_w + (len(spec["participants"]) - 1) * horizontal_gap
    rightmost_id = spec["participants"][-1]["id"]
    right_self_call = any(
        event.get("type") == "message"
        and event.get("from") == rightmost_id
        and event.get("to") == rightmost_id
        for event in spec["events"]
    )
    right_gutter = int(theme.get("sequence_right_self_loop_gutter", 150)) if right_self_call else 0
    required_w = content_w + margin * 2 + right_gutter
    canvas_w = max(700, required_w)
    left = margin + max(0, (canvas_w - required_w) // 2)
    participant_boxes: dict[str, tuple[int, int, int, int]] = {}
    lifelines: dict[str, int] = {}
    for index, participant in enumerate(spec["participants"]):
        x = left + index * (participant_w + horizontal_gap)
        participant_boxes[participant["id"]] = (x, top, participant_w, participant_h)
        lifelines[participant["id"]] = x + participant_w // 2
    first_event_y = top + participant_h + event_gap
    event_ys = [first_event_y + index * event_gap for index in range(len(spec["events"]))]
    timeline_bottom = (event_ys[-1] if event_ys else first_event_y) + event_gap
    mirror_height = participant_h + margin if mirror_sequence_participants(spec, theme) else 0
    canvas_h = max(380, timeline_bottom + mirror_height)
    return canvas_w, canvas_h, participant_boxes, lifelines, event_ys


def sequence_fragments(
    spec: dict[str, Any],
    event_ys: list[int],
) -> list[dict[str, Any]]:
    stack: list[dict[str, Any]] = []
    completed: list[dict[str, Any]] = []
    for index, event in enumerate(spec["events"]):
        if event["type"] == "fragment-start":
            stack.append(
                {
                    "id": event["id"],
                    "kind": event["kind"],
                    "label": event.get("label", ""),
                    "start_y": event_ys[index] - 24,
                    "depth": len(stack),
                    "branches": [],
                }
            )
        elif event["type"] == "fragment-branch":
            stack[-1]["branches"].append((event_ys[index], event["label"]))
        elif event["type"] == "fragment-end":
            fragment = stack.pop()
            fragment["end_y"] = event_ys[index] + 22
            completed.append(fragment)
    return sorted(completed, key=lambda item: (item["depth"], item["start_y"]))


def sequence_condition_label(label: str) -> str:
    normalized = normalize_label(label).strip()
    if not normalized:
        return ""
    if normalized.startswith("[") and normalized.endswith("]"):
        return normalized
    return f"[{normalized}]"


def sequence_activations(
    spec: dict[str, Any],
    event_ys: list[int],
) -> list[tuple[str, int, int, int]]:
    active: dict[str, list[int]] = {participant["id"]: [] for participant in spec["participants"]}
    intervals: list[tuple[str, int, int, int]] = []
    for event, y in zip(spec["events"], event_ys):
        if event["type"] != "message":
            continue
        if event.get("deactivate", False):
            starts = active[event["from"]]
            start_y = starts.pop()
            intervals.append((event["from"], start_y, y, len(starts)))
        if event.get("activate", False):
            active[event["to"]].append(y)
    return intervals


def sequence_message_points(
    event: dict[str, Any],
    y: int,
    lifelines: dict[str, int],
    theme: dict[str, Any],
) -> list[tuple[int, int]]:
    source_x = lifelines[event["from"]]
    target_x = lifelines[event["to"]]
    if source_x != target_x:
        return [(source_x, y), (target_x, y)]
    loop_width = int(theme.get("sequence_self_loop_width", 54))
    loop_height = int(theme.get("sequence_self_loop_height", 28))
    return [
        (source_x, y),
        (source_x + loop_width, y),
        (source_x + loop_width, y + loop_height),
        (source_x, y + loop_height),
    ]


def scale_rect(rect: tuple[int, int, int, int], scale: int) -> tuple[int, int, int, int]:
    return tuple(int(value * scale) for value in rect)  # type: ignore[return-value]


def arrow_polygon(x: float, y: float, dx: float, dy: float, size: float) -> list[tuple[float, float]]:
    length = math.hypot(dx, dy) or 1
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    return [
        (x, y),
        (x - ux * size + px * size * 0.5, y - uy * size + py * size * 0.5),
        (x - ux * size - px * size * 0.5, y - uy * size - py * size * 0.5),
    ]


def edge_points(source: tuple[int, int, int, int], target: tuple[int, int, int, int]) -> list[tuple[int, int]]:
    sx, sy, sw, sh = source
    tx, ty, tw, th = target
    scx, scy = sx + sw // 2, sy + sh // 2
    tcx, tcy = tx + tw // 2, ty + th // 2
    dx, dy = tcx - scx, tcy - scy
    # The profile reads top-to-bottom. Any vertically separated rows must
    # connect bottom-to-top even when peer nodes are far apart horizontally.
    vertically_separated = ty >= sy + sh or sy >= ty + th
    if vertically_separated:
        start = (scx, sy + sh) if dy >= 0 else (scx, sy)
        end = (tcx, ty) if dy >= 0 else (tcx, ty + th)
        mid_y = (start[1] + end[1]) // 2
        return [start, (start[0], mid_y), (end[0], mid_y), end]
    start = (sx + sw, scy) if dx >= 0 else (sx, scy)
    end = (tx, tcy) if dx >= 0 else (tx + tw, tcy)
    mid_x = (start[0] + end[0]) // 2
    return [start, (mid_x, start[1]), (mid_x, end[1]), end]


def simplify_path(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    compact: list[tuple[int, int]] = []
    for point in points:
        if not compact or point != compact[-1]:
            compact.append(point)
    index = 1
    while index < len(compact) - 1:
        previous, current, following = compact[index - 1], compact[index], compact[index + 1]
        if (previous[0] == current[0] == following[0]) or (previous[1] == current[1] == following[1]):
            compact.pop(index)
        else:
            index += 1
    return compact


def routing_channel(
    source_ids: list[str],
    target_ids: list[str],
    spec: dict[str, Any],
    positions: dict[str, tuple[int, int, int, int]],
    group_boxes: list[tuple[int, int, int, int, str, str]],
) -> int:
    nodes_by_id = {node["id"]: node for node in spec["nodes"]}
    boxes_by_id = {group_id: (x, y, w, h) for x, y, w, h, group_id, _ in group_boxes}
    source_groups = {nodes_by_id[node_id].get("group") for node_id in source_ids}
    target_groups = {nodes_by_id[node_id].get("group") for node_id in target_ids}
    if (
        len(source_groups) == 1
        and len(target_groups) == 1
        and source_groups != target_groups
        and None not in source_groups
        and None not in target_groups
    ):
        source_box = boxes_by_id.get(next(iter(source_groups)))
        target_box = boxes_by_id.get(next(iter(target_groups)))
        if source_box and target_box:
            source_bottom = source_box[1] + source_box[3]
            target_top = target_box[1]
            if source_bottom <= target_top:
                return (source_bottom + target_top) // 2
            target_bottom = target_box[1] + target_box[3]
            source_top = source_box[1]
            if target_bottom <= source_top:
                return (target_bottom + source_top) // 2

    source_bottoms = [positions[node_id][1] + positions[node_id][3] for node_id in source_ids]
    target_tops = [positions[node_id][1] for node_id in target_ids]
    if max(source_bottoms) <= min(target_tops):
        return (max(source_bottoms) + min(target_tops)) // 2
    source_tops = [positions[node_id][1] for node_id in source_ids]
    target_bottoms = [positions[node_id][1] + positions[node_id][3] for node_id in target_ids]
    return (min(source_tops) + max(target_bottoms)) // 2


def port_anchor(
    endpoint: str,
    other_endpoint: str,
    positions: dict[str, tuple[int, int, int, int]],
    nodes_by_id: dict[str, dict[str, Any]],
) -> tuple[tuple[int, int], str]:
    node_id, port_id = split_endpoint(endpoint)
    other_id, _ = split_endpoint(other_endpoint)
    x, y, width, height = positions[node_id]
    if port_id is not None:
        port = next(port for port in nodes_by_id[node_id].get("ports", []) if port["id"] == port_id)
        side = port["side"]
        offset = float(port.get("offset", 0.5))
        if side == "left":
            return (x, int(round(y + height * offset))), side
        if side == "right":
            return (x + width, int(round(y + height * offset))), side
        if side == "top":
            return (int(round(x + width * offset)), y), side
        return (int(round(x + width * offset)), y + height), side

    ox, oy, owidth, oheight = positions[other_id]
    center_x, center_y = x + width // 2, y + height // 2
    other_x, other_y = ox + owidth // 2, oy + oheight // 2
    if oy >= y + height:
        return (center_x, y + height), "bottom"
    if y >= oy + oheight:
        return (center_x, y), "top"
    if other_x >= center_x:
        return (x + width, center_y), "right"
    return (x, center_y), "left"


def side_vector(side: str) -> tuple[int, int]:
    return {
        "left": (-1, 0),
        "right": (1, 0),
        "top": (0, -1),
        "bottom": (0, 1),
    }[side]


def append_orthogonal(
    points: list[tuple[int, int]],
    target: tuple[int, int],
    horizontal_first: bool,
) -> None:
    current = points[-1]
    if current == target:
        return
    if current[0] != target[0] and current[1] != target[1]:
        bend = (target[0], current[1]) if horizontal_first else (current[0], target[1])
        if bend != current:
            points.append(bend)
    if points[-1] != target:
        points.append(target)


def compute_hardware_edge_paths(
    spec: dict[str, Any],
    positions: dict[str, tuple[int, int, int, int]],
) -> list[list[tuple[int, int]]]:
    nodes_by_id = {node["id"]: node for node in spec["nodes"]}
    paths: list[list[tuple[int, int]]] = []
    stub = 18
    for edge in spec["edges"]:
        start, start_side = port_anchor(edge["from"], edge["to"], positions, nodes_by_id)
        end, end_side = port_anchor(edge["to"], edge["from"], positions, nodes_by_id)
        start_vector = side_vector(start_side)
        end_vector = side_vector(end_side)
        start_stub = (start[0] + start_vector[0] * stub, start[1] + start_vector[1] * stub)
        end_stub = (end[0] + end_vector[0] * stub, end[1] + end_vector[1] * stub)
        explicit_points = [
            (int(round(point["x"])), int(round(point["y"])))
            for point in edge.get("points", [])
        ]

        path = [start]
        if start_stub != start:
            path.append(start_stub)
        waypoints = explicit_points + [end_stub]
        horizontal_first = start_side in {"left", "right"}
        for waypoint in waypoints:
            append_orthogonal(path, waypoint, horizontal_first)
            horizontal_first = not horizontal_first
        append_orthogonal(path, end, end_side in {"top", "bottom"})
        paths.append(simplify_path(path))
    return paths


def compute_layer_edge_paths(
    spec: dict[str, Any],
    group_boxes: list[tuple[int, int, int, int, str, str]],
) -> list[list[tuple[int, int]]]:
    boxes = {group_id: (x, y, width, height) for x, y, width, height, group_id, _ in group_boxes}
    return [
        simplify_path(edge_points(boxes[edge["from"]], boxes[edge["to"]]))
        for edge in spec.get("layer_edges", [])
    ]


def compute_edge_paths(
    spec: dict[str, Any],
    positions: dict[str, tuple[int, int, int, int]],
    group_boxes: list[tuple[int, int, int, int, str, str]],
) -> list[list[tuple[int, int]]]:
    if spec.get("type") == HARDWARE_ARCHITECTURE_TYPE:
        return compute_hardware_edge_paths(spec, positions)

    edges = spec["edges"]
    incoming: dict[str, list[int]] = defaultdict(list)
    outgoing: dict[str, list[int]] = defaultdict(list)
    for index, edge in enumerate(edges):
        incoming[edge["to"]].append(index)
        outgoing[edge["from"]].append(index)

    paths: list[list[tuple[int, int]] | None] = [None] * len(edges)

    # Convergences take priority so several inputs share one deliberate bus
    # instead of creating coincident arrowheads on a group border.
    for target_id, indexes in incoming.items():
        target = positions[target_id]
        downward_indexes = [
            index
            for index in indexes
            if positions[edges[index]["from"]][1] + positions[edges[index]["from"]][3] <= target[1]
        ]
        if len(downward_indexes) < 2:
            continue
        source_ids = [edges[index]["from"] for index in downward_indexes]
        channel_y = routing_channel(source_ids, [target_id], spec, positions, group_boxes)
        tx, ty, tw, _ = positions[target_id]
        end = (tx + tw // 2, ty)
        for index, source_id in zip(downward_indexes, source_ids):
            sx, sy, sw, sh = positions[source_id]
            start = (sx + sw // 2, sy + sh)
            paths[index] = simplify_path([start, (start[0], channel_y), (end[0], channel_y), end])

    # Fan-outs share a trunk and then split symmetrically in the routing
    # channel between rows or groups.
    for source_id, indexes in outgoing.items():
        source = positions[source_id]
        downward_indexes = [
            index
            for index in indexes
            if paths[index] is None and positions[edges[index]["to"]][1] >= source[1] + source[3]
        ]
        if len(downward_indexes) < 2:
            continue
        target_ids = [edges[index]["to"] for index in downward_indexes]
        channel_y = routing_channel([source_id], target_ids, spec, positions, group_boxes)
        sx, sy, sw, sh = positions[source_id]
        start = (sx + sw // 2, sy + sh)
        for index, target_id in zip(downward_indexes, target_ids):
            tx, ty, tw, _ = positions[target_id]
            end = (tx + tw // 2, ty)
            paths[index] = simplify_path([start, (start[0], channel_y), (end[0], channel_y), end])

    for index, edge in enumerate(edges):
        if paths[index] is not None:
            continue
        source = positions[edge["from"]]
        target = positions[edge["to"]]
        if target[1] >= source[1] + source[3]:
            channel_y = routing_channel([edge["from"]], [edge["to"]], spec, positions, group_boxes)
            start = (source[0] + source[2] // 2, source[1] + source[3])
            end = (target[0] + target[2] // 2, target[1])
            paths[index] = simplify_path([start, (start[0], channel_y), (end[0], channel_y), end])
        else:
            paths[index] = simplify_path(edge_points(source, target))

    return [path for path in paths if path is not None]


def drawio_label(label: str) -> str:
    return html.escape(normalize_label(label)).replace("\n", "<br>")


def drawio_node_label(node: dict[str, Any], font_size: int) -> str:
    title = drawio_label(
        f"{node['label']}（可选补全）" if node.get("inferred", False) else node["label"]
    )
    details = drawio_label(node.get("details", ""))
    if not details:
        return title
    details_size = max(12, font_size - 4)
    return f"<b>{title}</b><br><font style=\"font-size:{details_size}px\">{details}</font>"


def drawio_connection_style(path: list[tuple[int, int]]) -> str:
    if len(path) < 2:
        return "exitX=0.5;exitY=1;entryX=0.5;entryY=0;"
    start, after_start = path[0], path[1]
    before_end, end = path[-2], path[-1]
    if after_start[1] > start[1]:
        exit_style = "exitX=0.5;exitY=1;"
    elif after_start[1] < start[1]:
        exit_style = "exitX=0.5;exitY=0;"
    elif after_start[0] > start[0]:
        exit_style = "exitX=1;exitY=0.5;"
    else:
        exit_style = "exitX=0;exitY=0.5;"
    if end[1] > before_end[1]:
        entry_style = "entryX=0.5;entryY=0;"
    elif end[1] < before_end[1]:
        entry_style = "entryX=0.5;entryY=1;"
    elif end[0] > before_end[0]:
        entry_style = "entryX=0;entryY=0.5;"
    else:
        entry_style = "entryX=1;entryY=0.5;"
    return exit_style + entry_style


def drawio_port_connection_style(
    edge: dict[str, Any],
    path: list[tuple[int, int]],
    nodes_by_id: dict[str, dict[str, Any]],
) -> str:
    style = drawio_connection_style(path)
    for endpoint_key, prefix in (("from", "exit"), ("to", "entry")):
        node_id, port_id = split_endpoint(edge[endpoint_key])
        if port_id is None:
            continue
        port = next(port for port in nodes_by_id[node_id].get("ports", []) if port["id"] == port_id)
        offset = float(port.get("offset", 0.5))
        side = port["side"]
        x_value, y_value = {
            "left": (0.0, offset),
            "right": (1.0, offset),
            "top": (offset, 0.0),
            "bottom": (offset, 1.0),
        }[side]
        replacement = f"{prefix}X={x_value:g};{prefix}Y={y_value:g};{prefix}Dx=0;{prefix}Dy=0;"
        style = re.sub(
            rf"{prefix}X=[^;]+;{prefix}Y=[^;]+;",
            replacement,
            style,
            count=1,
        )
    return style


def add_drawio_absolute_edge(
    root: ET.Element,
    edge_id: str,
    value: str,
    style: str,
    points: list[tuple[int, int]],
) -> None:
    cell = ET.SubElement(
        root,
        "mxCell",
        {
            "id": edge_id,
            "value": drawio_label(value),
            "style": style,
            "edge": "1",
            "parent": "1",
        },
    )
    geometry = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
    ET.SubElement(geometry, "mxPoint", {"x": str(points[0][0]), "y": str(points[0][1]), "as": "sourcePoint"})
    ET.SubElement(geometry, "mxPoint", {"x": str(points[-1][0]), "y": str(points[-1][1]), "as": "targetPoint"})
    if len(points) > 2:
        interior = ET.SubElement(geometry, "Array", {"as": "points"})
        for x, y in points[1:-1]:
            ET.SubElement(interior, "mxPoint", {"x": str(x), "y": str(y)})


def write_sequence_drawio(
    spec: dict[str, Any],
    theme: dict[str, Any],
    output: Path,
) -> tuple[int, int]:
    canvas_w, canvas_h, participant_boxes, lifelines, event_ys = compute_sequence_layout(spec, theme)
    mxfile = ET.Element("mxfile", {"host": "Codex", "version": "1"})
    diagram = ET.SubElement(mxfile, "diagram", {"id": "page-1", "name": "Page-1"})
    model = ET.SubElement(
        diagram,
        "mxGraphModel",
        {
            "dx": "0",
            "dy": "0",
            "grid": "1",
            "gridSize": "10",
            "guides": "1",
            "tooltips": "1",
            "connect": "1",
            "arrows": "1",
            "fold": "1",
            "page": "1",
            "pageScale": "1",
            "pageWidth": str(max(850, canvas_w)),
            "pageHeight": str(max(1100, canvas_h)),
            "math": "0",
            "shadow": "0",
        },
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
    font_size = int(theme.get("sequence_message_font_size", theme["font_size"]))
    participant_font_size = int(theme.get("sequence_participant_font_size", theme["font_size"]))
    fragment_font_size = int(theme.get("sequence_fragment_font_size", max(14, font_size - 2)))
    margin = int(theme.get("sequence_canvas_margin", 42))
    participant_fill = theme.get("sequence_participant_fill", theme["node_fill"])
    participant_border = theme.get("sequence_participant_border", theme["node_border"])
    lifeline_color = theme.get("sequence_lifeline", theme["line"])
    message_color = theme.get("sequence_message", theme["line"])
    fragment_border = theme.get("sequence_fragment_border", theme["group_border"])
    note_fill = theme.get("sequence_note_fill", theme["group_fill"])
    mirror_participants = mirror_sequence_participants(spec, theme)

    for fragment in sequence_fragments(spec, event_ys):
        inset = fragment["depth"] * 12
        x = margin + inset
        y = fragment["start_y"]
        width = canvas_w - 2 * (margin + inset)
        height = fragment["end_y"] - y
        value = fragment["kind"]
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"FRAGMENT_{fragment['id']}",
                "value": drawio_label(value),
                "style": (
                    "rounded=0;whiteSpace=wrap;html=1;fillColor=none;"
                    f"strokeColor={fragment_border};fontColor={theme['text']};"
                    f"fontFamily=Microsoft YaHei;fontSize={fragment_font_size};"
                    "align=left;verticalAlign=top;spacingLeft=8;spacingTop=5;"
                ),
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {"x": str(x), "y": str(y), "width": str(width), "height": str(height), "as": "geometry"},
        )
        condition_label = sequence_condition_label(fragment["label"])
        if condition_label:
            condition_cell = ET.SubElement(
                root,
                "mxCell",
                {
                    "id": f"FRAGMENT_{fragment['id']}_CONDITION",
                    "value": drawio_label(condition_label),
                    "style": (
                        "text;html=1;strokeColor=none;fillColor=none;"
                        f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={fragment_font_size};"
                        "align=center;verticalAlign=middle;"
                    ),
                    "vertex": "1",
                    "parent": "1",
                },
            )
            ET.SubElement(
                condition_cell,
                "mxGeometry",
                {
                    "x": str(x + width // 2 - 130),
                    "y": str(y + 3),
                    "width": "260",
                    "height": "26",
                    "as": "geometry",
                },
            )
        for branch_index, (branch_y, branch_label) in enumerate(fragment["branches"], start=1):
            add_drawio_absolute_edge(
                root,
                f"FRAGMENT_{fragment['id']}_BRANCH_{branch_index}",
                sequence_condition_label(branch_label),
                (
                    "edgeStyle=none;rounded=0;html=1;dashed=1;dashPattern=8 6;"
                    f"strokeColor={fragment_border};strokeWidth=1;endArrow=none;"
                    f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={fragment_font_size};"
                ),
                [(x, branch_y), (x + width, branch_y)],
            )

    lifeline_top = max(box[1] + box[3] for box in participant_boxes.values())
    participant_height = next(iter(participant_boxes.values()))[3]
    bottom_header_y = canvas_h - margin - participant_height
    lifeline_bottom = bottom_header_y if mirror_participants else canvas_h - margin
    for participant_id, x in lifelines.items():
        add_drawio_absolute_edge(
            root,
            f"LIFELINE_{participant_id}",
            "",
            (
                "edgeStyle=none;rounded=0;html=1;"
                f"strokeColor={lifeline_color};strokeWidth=1;endArrow=none;"
            ),
            [(x, lifeline_top), (x, lifeline_bottom)],
        )

    activation_width = int(theme.get("sequence_activation_width", 14))
    for index, (participant_id, start_y, end_y, depth) in enumerate(sequence_activations(spec, event_ys), start=1):
        x = lifelines[participant_id] - activation_width // 2 + depth * 4
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"ACTIVATION_{index:03d}",
                "value": "",
                "style": (
                    "rounded=0;whiteSpace=wrap;html=1;"
                    f"fillColor={participant_fill};strokeColor={participant_border};strokeWidth=1;"
                ),
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {
                "x": str(x),
                "y": str(start_y),
                "width": str(activation_width),
                "height": str(max(12, end_y - start_y)),
                "as": "geometry",
            },
        )

    message_index = 0
    note_index = 0
    for event, y in zip(spec["events"], event_ys):
        if event["type"] == "message":
            message_index += 1
            kind = event.get("kind", "sync")
            dashed = "dashed=1;dashPattern=8 6;" if kind == "return" else ""
            end_arrow = "open" if kind == "async" else "block"
            add_drawio_absolute_edge(
                root,
                f"MESSAGE_{message_index:03d}",
                event["label"],
                (
                    "edgeStyle=none;rounded=0;html=1;"
                    f"strokeColor={message_color};strokeWidth={theme['arrow_width']};"
                    f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={font_size};"
                    f"startArrow=none;endArrow={end_arrow};endFill=1;" + dashed
                ),
                sequence_message_points(event, y, lifelines, theme),
            )
        elif event["type"] == "note":
            note_index += 1
            over_xs = [lifelines[participant_id] for participant_id in event["over"]]
            note_width = max(220, max(over_xs) - min(over_xs) + 120)
            note_height = 56
            x = (min(over_xs) + max(over_xs)) // 2 - note_width // 2
            cell = ET.SubElement(
                root,
                "mxCell",
                {
                    "id": f"NOTE_{note_index:03d}",
                    "value": drawio_label(event["label"]),
                    "style": (
                        "shape=note;whiteSpace=wrap;html=1;size=14;"
                        f"fillColor={note_fill};strokeColor={fragment_border};"
                        f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={max(14, font_size - 3)};"
                        "align=center;verticalAlign=middle;"
                    ),
                    "vertex": "1",
                    "parent": "1",
                },
            )
            ET.SubElement(
                cell,
                "mxGeometry",
                {
                    "x": str(x),
                    "y": str(y - note_height // 2),
                    "width": str(note_width),
                    "height": str(note_height),
                    "as": "geometry",
                },
            )

    participants_by_id = {participant["id"]: participant for participant in spec["participants"]}
    for participant_id, (x, y, width, height) in participant_boxes.items():
        participant = participants_by_id[participant_id]
        if participant.get("kind", "participant") == "actor":
            shape_style = "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;"
        else:
            shape_style = "rounded=0;"
        placements = [(participant_id, y)]
        if mirror_participants:
            placements.append((f"BOTTOM_{participant_id}", bottom_header_y))
        for cell_id, placement_y in placements:
            cell = ET.SubElement(
                root,
                "mxCell",
                {
                    "id": cell_id,
                    "value": drawio_label(participant["label"]),
                    "style": (
                        shape_style
                        + "whiteSpace=wrap;html=1;"
                        f"fillColor={participant_fill};strokeColor={participant_border};"
                        f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={participant_font_size};"
                        "align=center;verticalAlign=middle;strokeWidth=1;"
                    ),
                    "vertex": "1",
                    "parent": "1",
                },
            )
            ET.SubElement(
                cell,
                "mxGeometry",
                {
                    "x": str(x),
                    "y": str(placement_y),
                    "width": str(width),
                    "height": str(height),
                    "as": "geometry",
                },
            )

    ET.indent(mxfile, space="  ")
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(mxfile).write(output, encoding="utf-8", xml_declaration=True)
    return canvas_w, canvas_h


def write_drawio(
    spec: dict[str, Any],
    theme: dict[str, Any],
    output: Path,
) -> tuple[int, int]:
    if spec.get("type") == UML_SEQUENCE_TYPE:
        return write_sequence_drawio(spec, theme, output)
    canvas_w, canvas_h, positions, group_boxes = compute_layout(spec, theme)
    paths = compute_edge_paths(spec, positions, group_boxes)
    mxfile = ET.Element("mxfile", {"host": "Codex", "version": "1"})
    diagram = ET.SubElement(mxfile, "diagram", {"id": "page-1", "name": "Page-1"})
    model = ET.SubElement(
        diagram,
        "mxGraphModel",
        {
            "dx": "0",
            "dy": "0",
            "grid": "1",
            "gridSize": "10",
            "guides": "1",
            "tooltips": "1",
            "connect": "1",
            "arrows": "1",
            "fold": "1",
            "page": "1",
            "pageScale": "1",
            "pageWidth": str(max(850, canvas_w)),
            "pageHeight": str(max(1100, canvas_h)),
            "math": "0",
            "shadow": "0",
        },
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})

    font_size = int(theme["font_size"])
    group_font_size = int(theme["group_font_size"])
    nodes_by_id = {node["id"]: node for node in spec["nodes"]}
    for gx, gy, gw, gh, group_id, label in group_boxes:
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"GROUP_{group_id}",
                "value": drawio_label(label),
                "style": (
                    "rounded=0;whiteSpace=wrap;html=1;container=0;connectable=0;"
                    f"fillColor={theme['group_fill']};strokeColor={theme['group_border']};"
                    f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={group_font_size};"
                    "align=left;verticalAlign=top;spacingLeft=14;spacingTop=10;"
                ),
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {"x": str(gx), "y": str(gy), "width": str(gw), "height": str(gh), "as": "geometry"},
        )

    layer_paths = compute_layer_edge_paths(spec, group_boxes)
    drawio_edges: list[tuple[dict[str, Any], list[tuple[int, int]], str, str]] = []
    for edge, path in zip(spec["edges"], paths):
        source, _ = split_endpoint(edge["from"])
        target, _ = split_endpoint(edge["to"])
        drawio_edges.append((edge, path, source, target))
    for edge, path in zip(spec.get("layer_edges", []), layer_paths):
        drawio_edges.append((edge, path, f"GROUP_{edge['from']}", f"GROUP_{edge['to']}"))

    for index, (edge, path, source, target) in enumerate(drawio_edges, start=1):
        start_arrow = "block" if edge.get("kind", "normal") == "bidirectional" else "none"
        end_arrow = "none" if edge.get("kind", "normal") == "none" else "block"
        dashed = "dashed=1;dashPattern=8 6;" if edge.get("style", "solid") == "dashed" else ""
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": f"E{index:03d}",
                "value": drawio_label(edge.get("label", "")),
                "style": (
                    "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;"
                    f"strokeColor={theme['line']};strokeWidth={theme['arrow_width']};"
                    f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={font_size};"
                    f"startArrow={start_arrow};startFill=1;endArrow={end_arrow};endFill=1;"
                    + dashed
                    + drawio_port_connection_style(edge, path, nodes_by_id)
                ),
                "edge": "1",
                "parent": "1",
                "source": source,
                "target": target,
            },
        )
        geometry = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
        if len(path) > 2:
            points = ET.SubElement(geometry, "Array", {"as": "points"})
            for x, y in path[1:-1]:
                ET.SubElement(points, "mxPoint", {"x": str(x), "y": str(y)})

    shape_styles = {
        "process": "rounded=0;",
        "rounded": "rounded=1;arcSize=16;",
        "database": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=15;",
        "decision": "rhombus;perimeter=rhombusPerimeter;",
        "terminal": "rounded=1;arcSize=50;",
    }
    for node in spec["nodes"]:
        x, y, w, h = positions[node["id"]]
        shape = node.get("shape", "process")
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": node["id"],
                "value": drawio_node_label(node, font_size),
                "style": (
                    shape_styles[shape]
                    + "whiteSpace=wrap;html=1;"
                    f"fillColor={theme['node_fill']};strokeColor={theme['node_border']};"
                    f"fontColor={theme['text']};fontFamily=Microsoft YaHei;fontSize={font_size};"
                    "align=center;verticalAlign=middle;strokeWidth=2;"
                    + ("dashed=1;dashPattern=8 6;" if node.get("inferred", False) else "")
                ),
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {"x": str(x), "y": str(y), "width": str(w), "height": str(h), "as": "geometry"},
        )

    ET.indent(mxfile, space="  ")
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(mxfile).write(output, encoding="utf-8", xml_declaration=True)
    return canvas_w, canvas_h


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: str,
    max_width: int,
) -> None:
    x, y, w, h = rect
    lines = wrap_text(draw, text, font, max_width)
    line_boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    line_h = max((box[3] - box[1] for box in line_boxes), default=18)
    spacing = max(4, line_h // 4)
    total_h = len(lines) * line_h + max(0, len(lines) - 1) * spacing
    current_y = y + (h - total_h) / 2
    for line, box in zip(lines, line_boxes):
        line_w = box[2] - box[0]
        draw.text((x + (w - line_w) / 2, current_y - box[1]), line, font=font, fill=fill)
        current_y += line_h + spacing


def draw_polyline(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[int, int]],
    fill: str,
    width: int,
    dashed: bool = False,
) -> None:
    if not dashed:
        draw.line(points, fill=fill, width=width, joint="curve")
        return
    dash_length = max(8, width * 4)
    gap_length = max(6, width * 3)
    for start, end in zip(points, points[1:]):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length == 0:
            continue
        ux, uy = dx / length, dy / length
        distance = 0.0
        while distance < length:
            dash_end = min(distance + dash_length, length)
            draw.line(
                [
                    (start[0] + ux * distance, start[1] + uy * distance),
                    (start[0] + ux * dash_end, start[1] + uy * dash_end),
                ],
                fill=fill,
                width=width,
            )
            distance += dash_length + gap_length


def draw_dashed_rectangle(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[int, int, int, int],
    fill: str,
    width: int,
) -> None:
    left, top, right, bottom = bounds
    draw_polyline(
        draw,
        [(left, top), (right, top), (right, bottom), (left, bottom), (left, top)],
        fill,
        width,
        dashed=True,
    )


def draw_node_text(
    draw: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    node: dict[str, Any],
    title_font: ImageFont.ImageFont,
    detail_font: ImageFont.ImageFont,
    fill: str,
) -> None:
    details = normalize_label(node.get("details", ""))
    if not details:
        draw_centered_text(
            draw,
            rect,
            node_display_label(node, mark_inferred=True),
            title_font,
            fill,
            rect[2],
        )
        return

    title = normalize_label(node["label"])
    if node.get("inferred", False):
        title = f"{title}（可选补全）"
    title_lines = wrap_text(draw, title, title_font, rect[2])
    detail_lines = wrap_text(draw, details, detail_font, rect[2])
    title_box = draw.textbbox((0, 0), "国Ag", font=title_font)
    detail_box = draw.textbbox((0, 0), "国Ag", font=detail_font)
    title_height = max(1, title_box[3] - title_box[1])
    detail_height = max(1, detail_box[3] - detail_box[1])
    title_spacing = max(3, title_height // 5)
    detail_spacing = max(2, detail_height // 5)
    gap = max(5, title_height // 3)
    total_height = (
        len(title_lines) * title_height
        + max(0, len(title_lines) - 1) * title_spacing
        + gap
        + len(detail_lines) * detail_height
        + max(0, len(detail_lines) - 1) * detail_spacing
    )
    current_y = rect[1] + (rect[3] - total_height) / 2
    for line in title_lines:
        box = draw.textbbox((0, 0), line, font=title_font)
        line_width = box[2] - box[0]
        draw.text(
            (rect[0] + (rect[2] - line_width) / 2, current_y - box[1]),
            line,
            font=title_font,
            fill=fill,
        )
        current_y += title_height + title_spacing
    current_y += gap - title_spacing
    for line in detail_lines:
        box = draw.textbbox((0, 0), line, font=detail_font)
        line_width = box[2] - box[0]
        draw.text(
            (rect[0] + (rect[2] - line_width) / 2, current_y - box[1]),
            line,
            font=detail_font,
            fill=fill,
        )
        current_y += detail_height + detail_spacing


def render_sequence_png(
    spec: dict[str, Any],
    theme: dict[str, Any],
    output: Path,
    scale: int,
    dpi: int,
    font_override: str | None,
) -> tuple[int, int]:
    base_w, base_h, participant_boxes, lifelines, event_ys = compute_sequence_layout(spec, theme)
    image = Image.new("RGB", (base_w * scale, base_h * scale), theme["background"])
    draw = ImageDraw.Draw(image)
    font_path = resolve_font(theme, font_override)
    font = load_font(font_path, int(theme.get("sequence_participant_font_size", theme["font_size"])) * scale)
    small_font = load_font(font_path, int(theme.get("sequence_message_font_size", theme["font_size"])) * scale)
    fragment_font = load_font(
        font_path,
        int(theme.get("sequence_fragment_font_size", max(14, int(theme["font_size"]) - 4))) * scale,
    )
    border_w = int(theme["border_width"]) * scale
    arrow_w = int(theme["arrow_width"]) * scale
    margin = int(theme.get("sequence_canvas_margin", 42))
    participant_fill = theme.get("sequence_participant_fill", theme["node_fill"])
    participant_border = theme.get("sequence_participant_border", theme["node_border"])
    lifeline_color = theme.get("sequence_lifeline", theme["line"])
    message_color = theme.get("sequence_message", theme["line"])
    fragment_border = theme.get("sequence_fragment_border", theme["group_border"])
    note_fill = theme.get("sequence_note_fill", theme["group_fill"])
    mirror_participants = mirror_sequence_participants(spec, theme)

    for fragment in sequence_fragments(spec, event_ys):
        inset = fragment["depth"] * 12
        x = (margin + inset) * scale
        y = fragment["start_y"] * scale
        width = (base_w - 2 * (margin + inset)) * scale
        height = (fragment["end_y"] - fragment["start_y"]) * scale
        draw.rectangle(
            [x, y, x + width, y + height],
            fill=theme["background"],
            outline=fragment_border,
            width=max(scale, border_w // 2),
        )
        fragment_label = fragment["kind"]
        label_box = draw.textbbox((0, 0), fragment_label, font=fragment_font)
        pad_x, pad_y = 7 * scale, 4 * scale
        draw.rectangle(
            [x + scale, y + scale, x + label_box[2] - label_box[0] + 2 * pad_x, y + label_box[3] - label_box[1] + 2 * pad_y],
            fill=participant_fill,
            outline=fragment_border,
            width=max(1, scale),
        )
        draw.text((x + pad_x, y + pad_y - label_box[1]), fragment_label, font=fragment_font, fill=theme["text"])
        condition_label = sequence_condition_label(fragment["label"])
        if condition_label:
            condition_rect = (
                int(x + width / 2 - 140 * scale),
                y + 2 * scale,
                280 * scale,
                28 * scale,
            )
            draw.rectangle(
                [
                    condition_rect[0],
                    condition_rect[1],
                    condition_rect[0] + condition_rect[2],
                    condition_rect[1] + condition_rect[3],
                ],
                fill=theme["background"],
            )
            draw_centered_text(
                draw,
                condition_rect,
                condition_label,
                fragment_font,
                theme["text"],
                condition_rect[2],
            )
        for branch_y, branch_label in fragment["branches"]:
            branch_y_scaled = branch_y * scale
            draw_polyline(
                draw,
                [(x, branch_y_scaled), (x + width, branch_y_scaled)],
                fragment_border,
                max(1, scale),
                dashed=True,
            )
            branch_text = sequence_condition_label(branch_label)
            branch_box = draw.textbbox((0, 0), branch_text, font=fragment_font)
            branch_pad = 4 * scale
            branch_left = x + width / 2 - (branch_box[2] - branch_box[0]) / 2 - branch_pad
            draw.rectangle(
                [
                    branch_left,
                    branch_y_scaled,
                    branch_left + branch_box[2] - branch_box[0] + 2 * branch_pad,
                    branch_y_scaled + branch_box[3] - branch_box[1] + 2 * branch_pad,
                ],
                fill=theme["background"],
            )
            draw.text(
                (branch_left + branch_pad, branch_y_scaled + branch_pad - branch_box[1]),
                branch_text,
                font=fragment_font,
                fill=theme["text"],
            )

    lifeline_top = max(box[1] + box[3] for box in participant_boxes.values()) * scale
    participant_height = next(iter(participant_boxes.values()))[3]
    bottom_header_y = base_h - margin - participant_height
    lifeline_bottom = (bottom_header_y if mirror_participants else base_h - margin) * scale
    for x in lifelines.values():
        draw_polyline(
            draw,
            [(x * scale, lifeline_top), (x * scale, lifeline_bottom)],
            lifeline_color,
            max(1, scale),
            dashed=False,
        )

    activation_width = int(theme.get("sequence_activation_width", 14))
    for participant_id, start_y, end_y, depth in sequence_activations(spec, event_ys):
        x = (lifelines[participant_id] - activation_width // 2 + depth * 4) * scale
        draw.rectangle(
            [x, start_y * scale, x + activation_width * scale, max(start_y + 12, end_y) * scale],
            fill=participant_fill,
            outline=participant_border,
            width=max(1, scale),
        )

    for event, y in zip(spec["events"], event_ys):
        if event["type"] == "message":
            points = sequence_message_points(event, y, lifelines, theme)
            scaled_points = [(x * scale, py * scale) for x, py in points]
            kind = event.get("kind", "sync")
            draw_polyline(
                draw,
                scaled_points,
                message_color,
                arrow_w,
                dashed=kind == "return",
            )
            end, previous = scaled_points[-1], scaled_points[-2]
            polygon = arrow_polygon(
                end[0],
                end[1],
                end[0] - previous[0],
                end[1] - previous[1],
                11 * scale,
            )
            if kind == "async":
                draw.line([polygon[1], polygon[0], polygon[2]], fill=message_color, width=arrow_w)
            else:
                draw.polygon(polygon, fill=message_color)

            source_x = lifelines[event["from"]]
            target_x = lifelines[event["to"]]
            label_center_x = (source_x + target_x) // 2 if source_x != target_x else source_x + 32
            available_w = abs(target_x - source_x) - 20 if source_x != target_x else 210
            label_w = max(120, min(360, available_w))
            label_h = 46
            label_rect = (
                int((label_center_x - label_w / 2) * scale),
                int((y - label_h - 5) * scale),
                label_w * scale,
                label_h * scale,
            )
            draw.rectangle(
                [
                    label_rect[0],
                    label_rect[1],
                    label_rect[0] + label_rect[2],
                    label_rect[1] + label_rect[3],
                ],
                fill=theme["edge_label_fill"],
            )
            draw_centered_text(draw, label_rect, event["label"], small_font, theme["text"], label_rect[2])
        elif event["type"] == "note":
            over_xs = [lifelines[participant_id] for participant_id in event["over"]]
            note_width = max(220, max(over_xs) - min(over_xs) + 120)
            note_height = 56
            note_x = (min(over_xs) + max(over_xs)) // 2 - note_width // 2
            rect = scale_rect((note_x, y - note_height // 2, note_width, note_height), scale)
            draw.rectangle(
                [rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]],
                fill=note_fill,
                outline=fragment_border,
                width=max(1, scale),
            )
            draw_centered_text(
                draw,
                (rect[0] + 8 * scale, rect[1] + 5 * scale, rect[2] - 16 * scale, rect[3] - 10 * scale),
                event["label"],
                small_font,
                theme["text"],
                rect[2] - 16 * scale,
            )

    participants_by_id = {participant["id"]: participant for participant in spec["participants"]}
    def draw_sequence_participant(
        participant: dict[str, Any],
        rect_value: tuple[int, int, int, int],
    ) -> None:
        x, y, width, height = scale_rect(rect_value, scale)
        if participant.get("kind", "participant") == "actor":
            center_x = x + width // 2
            circle_r = 8 * scale
            circle_y = y + 12 * scale
            draw.ellipse(
                [center_x - circle_r, circle_y, center_x + circle_r, circle_y + 2 * circle_r],
                outline=participant_border,
                width=max(1, border_w // 2),
            )
            body_top = circle_y + 2 * circle_r
            body_bottom = body_top + 19 * scale
            draw.line(
                [(center_x, body_top), (center_x, body_bottom)],
                fill=participant_border,
                width=max(1, border_w // 2),
            )
            draw.line(
                [(center_x - 13 * scale, body_top + 7 * scale), (center_x + 13 * scale, body_top + 7 * scale)],
                fill=participant_border,
                width=max(1, border_w // 2),
            )
            draw.line(
                [(center_x, body_bottom), (center_x - 12 * scale, body_bottom + 13 * scale)],
                fill=participant_border,
                width=max(1, border_w // 2),
            )
            draw.line(
                [(center_x, body_bottom), (center_x + 12 * scale, body_bottom + 13 * scale)],
                fill=participant_border,
                width=max(1, border_w // 2),
            )
            draw_centered_text(
                draw,
                (x, y + height - 24 * scale, width, 24 * scale),
                participant["label"],
                small_font,
                theme["text"],
                width,
            )
        else:
            draw.rectangle(
                [x, y, x + width, y + height],
                fill=participant_fill,
                outline=participant_border,
                width=max(1, border_w // 2),
            )
            draw_centered_text(
                draw,
                (x + 8 * scale, y + 5 * scale, width - 16 * scale, height - 10 * scale),
                participant["label"],
                font,
                theme["text"],
                width - 16 * scale,
            )

    for participant_id, rect_value in participant_boxes.items():
        participant = participants_by_id[participant_id]
        draw_sequence_participant(participant, rect_value)
        if mirror_participants:
            draw_sequence_participant(
                participant,
                (rect_value[0], bottom_header_y, rect_value[2], rect_value[3]),
            )

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="PNG", dpi=(dpi, dpi), optimize=True)
    return image.size


def render_png(
    spec: dict[str, Any],
    theme: dict[str, Any],
    output: Path,
    scale: int,
    dpi: int,
    font_override: str | None,
) -> tuple[int, int]:
    if spec.get("type") == UML_SEQUENCE_TYPE:
        return render_sequence_png(spec, theme, output, scale, dpi, font_override)
    base_w, base_h, positions, group_boxes = compute_layout(spec, theme)
    image = Image.new("RGB", (base_w * scale, base_h * scale), theme["background"])
    draw = ImageDraw.Draw(image)
    font_path = resolve_font(theme, font_override)
    font = load_font(font_path, int(theme["font_size"]) * scale)
    detail_font = load_font(font_path, max(12, int(theme["font_size"]) - 4) * scale)
    group_font = load_font(font_path, int(theme["group_font_size"]) * scale)
    border_w = int(theme["border_width"]) * scale
    arrow_w = int(theme["arrow_width"]) * scale
    group_titles: list[tuple[int, int, str]] = []

    for gx, gy, gw, gh, _, label in group_boxes:
        rect = scale_rect((gx, gy, gw, gh), scale)
        draw.rectangle(
            [rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]],
            fill=theme["group_fill"],
            outline=theme["group_border"],
            width=border_w,
        )
        group_titles.append(((gx + 16) * scale, (gy + 10) * scale, label))

    edge_draws: list[tuple[list[tuple[int, int]], dict[str, Any]]] = []
    for edge, points in zip(spec["edges"], compute_edge_paths(spec, positions, group_boxes)):
        scaled = [(x * scale, y * scale) for x, y in points]
        draw_polyline(
            draw,
            scaled,
            theme["line"],
            arrow_w,
            dashed=edge.get("style", "solid") == "dashed",
        )
        edge_draws.append((scaled, edge))
    for edge, points in zip(spec.get("layer_edges", []), compute_layer_edge_paths(spec, group_boxes)):
        scaled = [(x * scale, y * scale) for x, y in points]
        draw_polyline(
            draw,
            scaled,
            theme["line"],
            arrow_w,
            dashed=edge.get("style", "solid") == "dashed",
        )
        edge_draws.append((scaled, edge))

    # Keep group headings in a compact upper-left label block. This avoids
    # hiding the central connector that enters a group from above.
    for title_x, title_y, label in group_titles:
        box = draw.textbbox((title_x, title_y), label, font=group_font)
        pad_x, pad_y = 7 * scale, 4 * scale
        draw.rectangle(
            [box[0] - pad_x, box[1] - pad_y, box[2] + pad_x, box[3] + pad_y],
            fill=theme["group_fill"],
        )
        draw.text((title_x, title_y - box[1] + title_y), label, font=group_font, fill=theme["text"])

    for node in spec["nodes"]:
        x, y, w, h = scale_rect(positions[node["id"]], scale)
        right, bottom = x + w, y + h
        shape = node.get("shape", "process")
        inferred = node.get("inferred", False)
        if shape == "process":
            draw.rectangle(
                [x, y, right, bottom],
                fill=theme["node_fill"],
                outline=None if inferred else theme["node_border"],
                width=border_w,
            )
            if inferred:
                draw_dashed_rectangle(draw, (x, y, right, bottom), theme["node_border"], border_w)
        elif shape in {"rounded", "terminal"}:
            radius = (h // 2 - 2 * scale) if shape == "terminal" else 14 * scale
            draw.rounded_rectangle(
                [x, y, right, bottom],
                radius=max(8 * scale, radius),
                fill=theme["node_fill"],
                outline=theme["node_border"],
                width=border_w,
            )
        elif shape == "decision":
            draw.polygon(
                [(x + w / 2, y), (right, y + h / 2), (x + w / 2, bottom), (x, y + h / 2)],
                fill=theme["node_fill"],
                outline=theme["node_border"],
            )
            draw.line(
                [(x + w / 2, y), (right, y + h / 2), (x + w / 2, bottom), (x, y + h / 2), (x + w / 2, y)],
                fill=theme["node_border"],
                width=border_w,
            )
        elif shape == "database":
            ellipse_h = min(h // 3, 24 * scale)
            draw.rectangle([x, y + ellipse_h // 2, right, bottom - ellipse_h // 2], fill=theme["node_fill"])
            draw.ellipse([x, y, right, y + ellipse_h], fill=theme["node_fill"], outline=theme["node_border"], width=border_w)
            draw.line([(x, y + ellipse_h // 2), (x, bottom - ellipse_h // 2)], fill=theme["node_border"], width=border_w)
            draw.line([(right, y + ellipse_h // 2), (right, bottom - ellipse_h // 2)], fill=theme["node_border"], width=border_w)
            draw.arc([x, bottom - ellipse_h, right, bottom], start=0, end=180, fill=theme["node_border"], width=border_w)
            draw.arc([x, bottom - ellipse_h, right, bottom], start=180, end=360, fill=theme["node_border"], width=border_w)

        text_rect = (x + 12 * scale, y + 7 * scale, w - 24 * scale, h - 14 * scale)
        if shape == "decision":
            text_rect = (x + w // 5, y + h // 5, w * 3 // 5, h * 3 // 5)
        draw_node_text(draw, text_rect, node, font, detail_font, theme["text"])

    # Draw arrowheads and edge labels last so node fills cannot hide them.
    for scaled, edge in edge_draws:
        if len(scaled) >= 2 and edge.get("kind", "normal") != "none":
            end, previous = scaled[-1], scaled[-2]
            draw.polygon(
                arrow_polygon(end[0], end[1], end[0] - previous[0], end[1] - previous[1], 11 * scale),
                fill=theme["line"],
            )
            if edge.get("kind", "normal") == "bidirectional":
                start, following = scaled[0], scaled[1]
                draw.polygon(
                    arrow_polygon(start[0], start[1], start[0] - following[0], start[1] - following[1], 11 * scale),
                    fill=theme["line"],
                )
        label = edge.get("label", "")
        if label:
            if len(scaled) >= 4:
                middle = (
                    (scaled[1][0] + scaled[2][0]) // 2,
                    (scaled[1][1] + scaled[2][1]) // 2,
                )
            else:
                middle = scaled[len(scaled) // 2]
            box = draw.textbbox((0, 0), label, font=font)
            lw, lh = box[2] - box[0], box[3] - box[1]
            pad = 5 * scale
            draw.rounded_rectangle(
                [middle[0] - lw / 2 - pad, middle[1] - lh / 2 - pad, middle[0] + lw / 2 + pad, middle[1] + lh / 2 + pad],
                radius=3 * scale,
                fill=theme["edge_label_fill"],
            )
            draw.text((middle[0] - lw / 2, middle[1] - lh / 2 - box[1]), label, font=font, fill=theme["text"])

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="PNG", dpi=(dpi, dpi), optimize=True)
    return image.size


def safe_basename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(".-")
    return cleaned or "diagram"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="UTF-8 diagram specification JSON")
    parser.add_argument("--output-dir", type=Path, default=Path.cwd(), help="Directory for .mmd and .png")
    parser.add_argument("--basename", help="Output basename; defaults to spec.name")
    parser.add_argument("--scale", type=int, default=2, choices=(1, 2, 3, 4), help="Raster scale")
    parser.add_argument("--dpi", type=int, default=180, choices=range(72, 601), metavar="72..600")
    parser.add_argument("--font", help="Optional .ttf/.ttc font path")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    try:
        spec = load_json(args.spec)
        validate_spec(spec)
        theme = theme_for_spec(spec, load_theme(Path(__file__).resolve().parent))
        if args.validate_only:
            if spec.get("type") == UML_SEQUENCE_TYPE:
                summary = {
                    "valid": True,
                    "participants": len(spec["participants"]),
                    "events": len(spec["events"]),
                    "messages": sum(event["type"] == "message" for event in spec["events"]),
                }
            else:
                summary = {"valid": True, "nodes": len(spec["nodes"]), "edges": len(spec["edges"])}
            print(json.dumps(summary, ensure_ascii=False))
            return 0

        basename = safe_basename(args.basename or spec["name"])
        output_dir = args.output_dir.resolve()
        mmd_path = output_dir / f"{basename}.mmd"
        png_path = output_dir / f"{basename}.png"
        drawio_path = output_dir / f"{basename}.drawio"
        output_dir.mkdir(parents=True, exist_ok=True)
        mmd_path.write_text(generate_mermaid(spec, theme), encoding="utf-8")
        write_drawio(spec, theme, drawio_path)
        width, height = render_png(spec, theme, png_path, args.scale, args.dpi, args.font)
        summary = {
            "mermaid": str(mmd_path),
            "png": str(png_path),
            "drawio": str(drawio_path),
            "width": width,
            "height": height,
        }
        if spec.get("type") == UML_SEQUENCE_TYPE:
            summary.update(
                {
                    "participants": len(spec["participants"]),
                    "events": len(spec["events"]),
                    "messages": sum(event["type"] == "message" for event in spec["events"]),
                }
            )
        else:
            summary.update({"nodes": len(spec["nodes"]), "edges": len(spec["edges"])})
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    except (OSError, SpecError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
