from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .registry import (
    PROJECT_ROOT,
    SCHEMA_VERSION,
    TraceabilityError,
    serialize_records,
    text_sha256,
    validate_records,
)


TECHNICAL_REQUIREMENTS_PATH = (
    PROJECT_ROOT / "config" / "AIS船舶自动识别系统技术要求.md"
)
FUNCTION_DESIGN_PATH = (
    PROJECT_ROOT
    / "process"
    / "ais_bid_solution_test"
    / "markdown"
    / "system_function_design.md"
)
BOOTSTRAP_TIMESTAMP = "2026-07-29T00:00:00+08:00"

CATEGORY_BY_SECTION = {
    "3.1": "GEN",
    "3.2": "FUN",
    "3.3": "PER",
    "3.4": "IF",
    "3.5": "PHY",
    "3.6": "SW",
    "3.7": "QUAL",
    "3.7.6": "ENV",
    "4": "SCH",
    "5.1": "ACC",
    "5.2": "DEL",
    "5.3": "DEL",
    "6": "SVC",
    "7": "GEN",
}

FUNCTION_NAMES = [
    "电源供给与上电启动功能",
    "上位机通信与接口转换功能",
    "AIS 信息接收与上报功能",
    "外部导航信息接收功能",
    "AIS 信息发射功能",
    "AIS 发射远程控制功能",
    "设备参数配置功能",
    "自检、状态上报与异常恢复功能",
]

FUNCTION_REQUIREMENT_PHRASES = {
    "FUN-001": [
        "供电             | DC 27 V，允许范围 18 V～36 V",
        "额定功耗         | ≤ 50 W",
        "软件出厂时固化到板上 Flash，上电后自动加载启动",
    ],
    "FUN-002": [
        "网络接口         | 1 个 10/100 Mbps 自适应以太网通信接口",
        "与上位机的软件接口以双方确认的软件接口协议为准",
    ],
    "FUN-003": [
        "接收其他船只的 AIS 信号，解析后按标准 AIVDM数据格式传递给上位机",
        "AIS 信号监听范围 | 可稳定监听并捕获半径 5 km 范围内的船舶 AIS 信号",
    ],
    "FUN-004": [
        "兼容 NMEA-0183 通信协议",
        "工作过程中无需外接 GNSS 定位天线",
    ],
    "FUN-005": [
        "并以此作为本机船舶基础信息完成 AIS 信号发射",
        "全程依托外部输入的导航数据独立运行",
    ],
    "FUN-006": [
        "具备控制发射功能，支持上位机通过通信指令远程开启、关闭 AIS 信号发射通道",
    ],
    "FUN-007": [
        "可对设备进行配置，包括 IP 地址、名称等",
    ],
    "FUN-008": [
        "具备自检功能，并可将自检结果通知上位机",
        "设备异常掉电或重新上电后应能够正常恢复运行",
        "软件应对外部输入数据和控制指令进行有效性检查",
    ],
}


def _section_category(section: str) -> str:
    candidates = sorted(CATEGORY_BY_SECTION, key=len, reverse=True)
    for prefix in candidates:
        if section == prefix or section.startswith(prefix + "."):
            return CATEGORY_BY_SECTION[prefix]
    return "GEN"


def _clean_name(raw: str) -> str:
    text = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s*", "", raw)
    if text.startswith("|") and text.endswith("|"):
        cells = [cell.strip() for cell in text.strip("|").split("|")]
        text = cells[0] if cells else text
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= 60 else text[:57] + "…"


def _is_leadin(text: str) -> bool:
    stripped = text.strip()
    return stripped.endswith(("以下功能：", "以下要求：", "以下要求:", "以下功能:"))


def parse_requirement_source(path: Path = TECHNICAL_REQUIREMENTS_PATH) -> list[dict[str, Any]]:
    source_text = path.read_text(encoding="utf-8")
    lines = source_text.splitlines()
    records: list[dict[str, Any]] = []
    section = ""
    section_counts: dict[tuple[str, str], int] = defaultdict(int)
    category_counts: dict[str, int] = defaultdict(int)
    table_index: dict[str, int] = defaultdict(int)
    active_table = False
    table_row_index = 0
    paragraph_lines: list[str] = []

    def add_record(raw_text: str, kind: str, locator_suffix: str) -> None:
        if not section or int(section.split(".", 1)[0]) < 3:
            return
        if _is_leadin(raw_text):
            return
        category = _section_category(section)
        category_counts[category] += 1
        object_id = f"REQ-{category}-{category_counts[category]:03d}"
        relative_path = path.relative_to(PROJECT_ROOT).as_posix()
        records.append(
            {
                "record_type": "object",
                "schema_version": SCHEMA_VERSION,
                "id": object_id,
                "object_type": "REQ",
                "category": category,
                "name": _clean_name(raw_text),
                "description": "",
                "source": {
                    "document_code": "RSC1.AIS.JY",
                    "path": relative_path,
                    "locator": f"{section}/{locator_suffix}",
                    "text": raw_text,
                    "sha256": text_sha256(raw_text),
                },
                "version": "1.0",
                "baseline": "未建立",
                "status": "active",
                "created_at": BOOTSTRAP_TIMESTAMP,
                "updated_at": BOOTSTRAP_TIMESTAMP,
            }
        )

    def flush_paragraph() -> None:
        nonlocal paragraph_lines
        if not paragraph_lines:
            return
        raw_text = "\n".join(paragraph_lines)
        section_counts[(section, "paragraph")] += 1
        add_record(
            raw_text,
            "paragraph",
            f"paragraph-{section_counts[(section, 'paragraph')]:03d}",
        )
        paragraph_lines = []

    for line in lines:
        heading = re.match(r"^#{1,6}\s+(\d+(?:\.\d+)*)[.、]?\s*(.*)$", line)
        if heading:
            flush_paragraph()
            section = heading.group(1)
            active_table = False
            continue
        if re.match(r"^#{1,6}\s+", line):
            flush_paragraph()
            active_table = False
            continue
        if not line.strip():
            flush_paragraph()
            active_table = False
            continue
        if line.lstrip().startswith("|"):
            flush_paragraph()
            if re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", line):
                active_table = True
                table_row_index = 0
                continue
            if not active_table:
                active_table = True
                table_index[section] += 1
                table_row_index = -1
                continue
            table_row_index += 1
            add_record(
                line,
                "table-row",
                f"table-{table_index[section]:03d}/row-{table_row_index:03d}",
            )
            continue
        active_table = False
        list_match = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line)
        if list_match:
            flush_paragraph()
            section_counts[(section, "list")] += 1
            add_record(
                line,
                "list",
                f"list-{section_counts[(section, 'list')]:03d}",
            )
            continue
        paragraph_lines.append(line)
    flush_paragraph()
    return records


def parse_function_objects(path: Path = FUNCTION_DESIGN_PATH) -> list[dict[str, Any]]:
    content = path.read_text(encoding="utf-8")
    headings = [
        (match.group(1), match.group(0))
        for match in re.finditer(r"^###\s+(.+)$", content, flags=re.MULTILINE)
    ]
    actual_names = [name for name, _ in headings]
    if actual_names != FUNCTION_NAMES:
        raise TraceabilityError(
            "现有功能标题与受控回填清单不一致："
            f"期望 {FUNCTION_NAMES}，实际 {actual_names}"
        )
    relative_path = path.relative_to(PROJECT_ROOT).as_posix()
    return [
        {
            "record_type": "object",
            "schema_version": SCHEMA_VERSION,
            "id": f"FUN-{index:03d}",
            "object_type": "FUN",
            "category": None,
            "name": name,
            "description": "",
            "source": {
                "document_code": "RSC1.AIS.FB",
                "path": relative_path,
                "locator": f"系统功能设计/{name}",
                "text": raw_heading,
                "sha256": text_sha256(raw_heading),
            },
            "version": "1.0",
            "baseline": "未建立",
            "status": "active",
            "created_at": BOOTSTRAP_TIMESTAMP,
            "updated_at": BOOTSTRAP_TIMESTAMP,
        }
        for index, (name, raw_heading) in enumerate(headings, start=1)
    ]


def _find_requirement_by_phrase(
    requirements: Iterable[dict[str, Any]],
    phrase: str,
) -> dict[str, Any]:
    matches = [
        record for record in requirements if phrase in record["source"]["text"]
    ]
    if len(matches) != 1:
        raise TraceabilityError(
            f"关系回填短语必须唯一命中一条要求：{phrase!r}，实际 {len(matches)} 条"
        )
    return matches[0]


def build_initial_records() -> list[dict[str, Any]]:
    requirements = parse_requirement_source()
    functions = parse_function_objects()
    records: list[dict[str, Any]] = [*requirements, *functions]
    relation_index = 0
    for function_id, phrases in FUNCTION_REQUIREMENT_PHRASES.items():
        for phrase in phrases:
            requirement = _find_requirement_by_phrase(requirements, phrase)
            relation_index += 1
            source = requirement["source"]
            records.append(
                {
                    "record_type": "relation",
                    "schema_version": SCHEMA_VERSION,
                    "id": f"REL-{relation_index:04d}",
                    "relation_type": "realized_by",
                    "from_id": requirement["id"],
                    "to_id": function_id,
                    "source": dict(source),
                    "status": "active",
                    "created_at": BOOTSTRAP_TIMESTAMP,
                    "updated_at": BOOTSTRAP_TIMESTAMP,
                }
            )
    validate_records(records)
    return records


def bootstrap_registry(output_path: Path, *, overwrite: bool = False) -> None:
    if output_path.exists() and not overwrite:
        raise TraceabilityError(f"拒绝覆盖已有追踪库：{output_path}")
    records = build_initial_records()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(serialize_records(records), encoding="utf-8", newline="\n")
