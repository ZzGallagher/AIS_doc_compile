from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MARKDOWN = ROOT / "config" / "SSS_requirements.md"
REGISTRY = ROOT / "config" / "traceability" / "registry.jsonl"
OUTPUT = ROOT / "process" / "ais_sss_requirements_20260731" / "intermediate" / "trace_delta_source_linebreak.json"
SOURCE_PATH = "config/SSS_requirements.md"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> None:
    lines = MARKDOWN.read_text(encoding="utf-8").splitlines()
    registry = [json.loads(line) for line in REGISTRY.read_text(encoding="utf-8").splitlines() if line.strip()]
    objects = {
        record["name"]: record
        for record in registry
        if record.get("record_type") == "object" and str(record.get("name", "")).startswith("AIS_SSS_")
    }
    updates = []
    section = ""
    count = 0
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
            record = objects.get(identifier)
            if record is None:
                raise KeyError(f"追踪库中不存在需求对象：{identifier}")
            block = f"需求标识符：{identifier}\n\n{description}"
            source = {
                "document_code": "RSC1.AIS.SSS",
                "path": SOURCE_PATH,
                "locator": f"{section}/需求标识符：{identifier}",
                "text": block,
                "sha256": sha256(block),
            }
            updates.append({"id": record["id"], "set": {"source": source}})
            count += 1
            index += 2
        index += 1
    if count != 78 or len(updates) != 78:
        raise ValueError(f"需求数量不符合预期：{count}")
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
