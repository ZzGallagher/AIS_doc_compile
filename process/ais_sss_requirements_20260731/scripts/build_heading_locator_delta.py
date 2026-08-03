from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MARKDOWN = ROOT / "config" / "SSS_requirements.md"
REGISTRY = ROOT / "config" / "traceability" / "registry.jsonl"
OUTPUT = ROOT / "process" / "ais_sss_requirements_20260731" / "intermediate" / "trace_delta_heading_locator.json"


def main() -> None:
    lines = MARKDOWN.read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in REGISTRY.read_text(encoding="utf-8").splitlines() if line.strip()]
    objects = {
        record["name"]: record
        for record in records
        if record.get("record_type") == "object" and str(record.get("name", "")).startswith("AIS_SSS_")
    }
    updates = []
    section = ""
    for line in lines:
        if line.startswith("## "):
            section = line[3:]
        elif line.startswith("需求标识符：") and section == "系统能力需求":
            identifier = line.split("：", 1)[1]
            record = objects[identifier]
            source = dict(record["source"])
            source["locator"] = f"系统能力需求/需求标识符：{identifier}"
            updates.append({"id": record["id"], "set": {"source": source}})
    if len(updates) != 16:
        raise ValueError(f"系统能力需求定位数量不符合预期：{len(updates)}")
    delta = {
        "target_kind": "non_word",
        "validation": {"content_validated": True},
        "objects": [],
        "relations": [],
        "updates": updates,
    }
    OUTPUT.write_text(json.dumps(delta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"updates={len(updates)} output={OUTPUT}")


if __name__ == "__main__":
    main()
