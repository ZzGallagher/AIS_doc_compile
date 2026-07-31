from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MARKDOWN = ROOT / "config" / "SSS_requirements.md"
REGISTRY = ROOT / "config" / "traceability" / "registry.jsonl"
OUTPUT = ROOT / "process" / "ais_sss_requirements_20260731" / "intermediate" / "trace_delta.json"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_requirements() -> list[tuple[str, str, str]]:
    section = ""
    lines = MARKDOWN.read_text(encoding="utf-8").splitlines()
    requirements: list[tuple[str, str, str]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("## "):
            section = line[3:]
        elif line.startswith("需求标识符："):
            if index + 2 >= len(lines) or lines[index + 1] != "" or not lines[index + 2].strip():
                raise ValueError(f"需求 {line} 不是标识符行、空行、描述行结构")
            identifier = line.split("：", 1)[1]
            description = lines[index + 2]
            requirements.append((section, identifier, description))
            index += 2
        index += 1
    return requirements


def source_map(identifier: str) -> list[str]:
    exact = {
        "AIS_SSS_SYSTEM_PURPOSE": ["REQ-GEN-001"],
        "AIS_SSS_SYSTEM_COMPOSITION": ["REQ-GEN-002"],
        "AIS_SSS_SYSTEM_CONFIGURATION": ["REQ-GEN-003", "REQ-GEN-004"],
        "AIS_SSS_STARTUP_STATE": ["REQ-SW-001"],
        "AIS_SSS_TRANSMIT_RECEIVE_STATE": ["REQ-FUN-002"],
        "AIS_SSS_AIS_SIGNAL_RECEIVE": ["REQ-FUN-001"],
        "AIS_SSS_AIS_MESSAGE_PROCESSING": ["REQ-FUN-001"],
        "AIS_SSS_AIVDM_RESULT_OUTPUT": ["REQ-FUN-001"],
        "AIS_SSS_REMOTE_TRANSMIT_CONTROL": ["REQ-FUN-002"],
        "AIS_SSS_TRANSMIT_ENABLE_BEHAVIOR": ["REQ-FUN-002"],
        "AIS_SSS_TRANSMIT_DISABLE_BEHAVIOR": ["REQ-FUN-002"],
        "AIS_SSS_NAVIGATION_DATA_RECEIVE": ["REQ-FUN-003"],
        "AIS_SSS_NMEA_PROTOCOL_COMPATIBILITY": ["REQ-FUN-003"],
        "AIS_SSS_NAVIGATION_DATA_VALIDATION": ["REQ-FUN-003"],
        "AIS_SSS_EXTERNAL_NAVIGATION_OPERATION": ["REQ-FUN-004"],
        "AIS_SSS_PPS_INDEPENDENT_OPERATION": ["REQ-FUN-004"],
        "AIS_SSS_DEVICE_CONFIGURATION": ["REQ-SW-002"],
        "AIS_SSS_SELF_CHECK": ["REQ-SW-003"],
        "AIS_SSS_SELF_CHECK_REPORT": ["REQ-SW-003"],
        "AIS_SSS_EXTERNAL_INPUT_PROTECTION": ["REQ-QUAL-002"],
        "AIS_SSS_COMMUNICATION_EXCEPTION_BEHAVIOR": ["REQ-QUAL-001"],
        "AIS_SSS_SAMPLE_ONE_POWER_INTERFACE": ["REQ-IF-001"],
        "AIS_SSS_SAMPLE_ONE_ETHERNET_INTERFACE": ["REQ-IF-002"],
        "AIS_SSS_SAMPLE_ONE_RF_INTERFACE": ["REQ-IF-003"],
        "AIS_SSS_SAMPLE_ONE_FEEDER": ["REQ-IF-004"],
        "AIS_SSS_SAMPLE_TWO_POWER_INTERFACE": ["REQ-IF-005"],
        "AIS_SSS_SAMPLE_TWO_ETHERNET_INTERFACE": ["REQ-IF-006"],
        "AIS_SSS_SAMPLE_TWO_RF_INTERFACE": ["REQ-IF-007"],
        "AIS_SSS_SAMPLE_TWO_FEEDER": ["REQ-IF-010"],
        "AIS_SSS_SAMPLE_TWO_CONNECTOR_SUPPLY": ["REQ-IF-009"],
        "AIS_SSS_ANTENNA_INTERFACE": ["REQ-IF-011"],
        "AIS_SSS_UPPER_COMPUTER_INTERFACE": ["REQ-IF-002", "REQ-IF-006"],
        "AIS_SSS_SOFTWARE_PROTOCOL_INTERFACE": ["REQ-SW-004"],
        "AIS_SSS_NAVIGATION_INTERFACE": ["REQ-FUN-003", "REQ-SW-004"],
        "AIS_SSS_INTERNAL_POWER_INTERFACE": ["IF-004"],
        "AIS_SSS_INTERNAL_TTL_INTERFACE": ["IF-005"],
        "AIS_SSS_INTERNAL_RF_PROCESSING_INTERFACE": ["IF-006"],
        "AIS_SSS_INTERNAL_DATA_DIRECTION": ["IF-005"],
        "AIS_SSS_INTERNAL_INTERFACE_BOUNDARY": ["IF-004", "IF-005", "IF-006"],
        "AIS_SSS_AIS_DATA_CONTENT": ["REQ-GEN-001"],
        "AIS_SSS_AIVDM_DATA_FORMAT": ["REQ-FUN-001"],
        "AIS_SSS_NAVIGATION_DATA_CONTENT": ["REQ-FUN-003"],
        "AIS_SSS_TRANSMIT_CONTROL_DATA": ["REQ-FUN-002"],
        "AIS_SSS_CONFIGURATION_DATA": ["REQ-SW-002"],
        "AIS_SSS_STATUS_DATA": ["REQ-SW-003"],
        "AIS_SSS_INVALID_DATA_ISOLATION": ["REQ-QUAL-002"],
        "AIS_SSS_DATA_PURPOSE_SEPARATION": ["REQ-SW-002", "REQ-SW-004"],
        "AIS_SSS_SAMPLE_QUANTITY": ["REQ-GEN-003", "REQ-GEN-004"],
        "AIS_SSS_SAMPLE_ONE_PHYSICAL_ADAPTABILITY": ["REQ-PHY-001"],
        "AIS_SSS_SAMPLE_TWO_PHYSICAL_ADAPTABILITY": ["REQ-PHY-002"],
        "AIS_SSS_ANTENNA_PHYSICAL_ADAPTABILITY": ["REQ-PHY-003"],
        "AIS_SSS_SAMPLE_ONE_INSTALLATION_ADAPTABILITY": ["REQ-PHY-001", "REQ-IF-001", "REQ-IF-002", "REQ-IF-003"],
        "AIS_SSS_SAMPLE_TWO_INSTALLATION_ADAPTABILITY": ["REQ-PHY-002", "REQ-IF-005", "REQ-IF-006", "REQ-IF-007"],
        "AIS_SSS_POWER_ADAPTABILITY": ["REQ-PER-002"],
        "AIS_SSS_NETWORK_ADAPTABILITY": ["REQ-PER-004"],
        "AIS_SSS_ELECTRICAL_SAFETY": ["REQ-QUAL-002"],
        "AIS_SSS_INTERFACE_SAFETY": ["REQ-QUAL-002"],
        "AIS_SSS_COMMUNICATION_SAFETY": ["REQ-QUAL-002"],
        "AIS_SSS_INPUT_SAFETY_CHECK": ["REQ-QUAL-002"],
        "AIS_SSS_TRANSMIT_CONTROL_SAFETY": ["REQ-FUN-002"],
        "AIS_SSS_OPERATING_TEMPERATURE": ["REQ-ENV-002"],
        "AIS_SSS_STORAGE_TEMPERATURE": ["REQ-ENV-003"],
        "AIS_SSS_SAMPLE_TWO_ENVIRONMENT_TEST": ["REQ-ENV-004"],
        "AIS_SSS_ENVIRONMENT_FUNCTION_MAINTENANCE": ["REQ-ENV-001", "REQ-ENV-004"],
        "AIS_SSS_CONTINUOUS_RELIABILITY": ["REQ-QUAL-001"],
        "AIS_SSS_COMMUNICATION_RECOVERY": ["REQ-QUAL-001"],
        "AIS_SSS_POWER_CYCLE_RECOVERY": ["REQ-QUAL-001", "REQ-SW-001"],
        "AIS_SSS_MAINTAINABILITY": ["REQ-QUAL-004"],
        "AIS_SSS_FAULT_LOCALIZATION": ["REQ-QUAL-004"],
        "AIS_SSS_SUPPORTABILITY_DOCUMENTS": ["REQ-QUAL-003"],
        "AIS_SSS_SUPPORTABILITY_USE": ["REQ-QUAL-003"],
        "AIS_SSS_CONFIGURATION_SOFTWARE": ["REQ-DEL-003", "REQ-SW-002"],
        "AIS_SSS_AIS_LISTENING_RANGE": ["REQ-PER-001"],
        "AIS_SSS_RATED_POWER": ["REQ-PER-003"],
        "AIS_SSS_TESTABILITY_FUNCTION": ["REQ-QUAL-005"],
        "AIS_SSS_TESTABILITY_PERFORMANCE": ["REQ-QUAL-005", "REQ-PER-001", "REQ-PER-002", "REQ-PER-003", "REQ-PER-004"],
        "AIS_SSS_TESTABILITY_ENVIRONMENT": ["REQ-QUAL-005", "REQ-ENV-004"],
    }
    if identifier == "AIS_SSS_CONFIDENTIALITY_SCOPE":
        return []
    try:
        return exact[identifier]
    except KeyError as exc:
        raise KeyError(f"未配置上游来源：{identifier}") from exc


def category(section: str, identifier: str) -> str:
    if section == "系统功能需求" or section == "系统内部数据需求":
        return "FUN"
    if section in {"系统外部接口需求", "系统内部接口需求"}:
        return "IF"
    if section == "适应性需求":
        return "PHY"
    if section == "系统环境适应性需求":
        return "ENV"
    if identifier in {"AIS_SSS_AIS_LISTENING_RANGE", "AIS_SSS_RATED_POWER"}:
        return "PER"
    return "QUAL" if section in {"保密性需求", "安全性需求", "其他质量特性需求"} else "GEN"


def main() -> None:
    records = [json.loads(line) for line in REGISTRY.read_text(encoding="utf-8").splitlines() if line.strip()]
    objects = {record["id"]: record for record in records if record.get("record_type") == "object"}
    requirements = read_requirements()
    if len(requirements) != 78 or len({item[1] for item in requirements}) != 78:
        raise ValueError(f"需求数量或标识符不符合预期：{len(requirements)}")

    delta_objects = []
    delta_relations = []
    for section, identifier, description in requirements:
        block = f"需求标识符：{identifier}\n\n{description}"
        source = {
            "document_code": "RSC1.AIS.SSS",
            "path": "config/SSS_requirements.md",
            "locator": f"{section}/需求标识符：{identifier}",
            "text": block,
        }
        source["sha256"] = sha256(source["text"])
        temp_id = f"@{identifier}"
        delta_objects.append({
            "temp_id": temp_id,
            "object_type": "REQ",
            "category": category(section, identifier),
            "name": identifier,
            "description": description,
            "source": source,
        })
        for source_id in source_map(identifier):
            if source_id not in objects:
                raise KeyError(f"追踪库中不存在上游对象：{source_id}")
            delta_relations.append({
                "relation_type": "derived_from",
                "from_id": temp_id,
                "to_id": source_id,
                "source": objects[source_id]["source"],
            })

    delta = {
        "target_kind": "non_word",
        "validation": {"content_validated": True},
        "objects": delta_objects,
        "relations": delta_relations,
    }
    OUTPUT.write_text(json.dumps(delta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"objects={len(delta_objects)} relations={len(delta_relations)} output={OUTPUT}")


if __name__ == "__main__":
    main()
