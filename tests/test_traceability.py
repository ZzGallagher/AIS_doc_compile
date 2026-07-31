from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from tools.traceability.bootstrap import (
    TECHNICAL_REQUIREMENTS_PATH,
    build_initial_records,
)
from tools.traceability.registry import (
    DEFAULT_REPORT_PATH,
    TraceabilityError,
    _active_graph,
    _semantic_adjacency,
    audit_records,
    apply_delta_to_records,
    build_context,
    commit_delta,
    serialize_records,
    validate_records,
)


class TraceabilityBootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build_initial_records()

    def test_bootstrap_imports_controlled_requirements_and_eight_functions(self):
        objects = [
            record for record in self.records if record["record_type"] == "object"
        ]
        relations = [
            record for record in self.records if record["record_type"] == "relation"
        ]

        self.assertEqual(len(objects), 62)
        self.assertEqual(len(relations), 16)
        self.assertEqual(
            [record["id"] for record in objects if record["object_type"] == "FUN"],
            [f"FUN-{index:03d}" for index in range(1, 9)],
        )
        validate_records(self.records)

    def test_requirement_text_is_preserved_verbatim(self):
        requirement = next(
            record for record in self.records if record["id"] == "REQ-FUN-001"
        )
        source_text = TECHNICAL_REQUIREMENTS_PATH.read_text(encoding="utf-8")

        self.assertEqual(
            requirement["source"]["text"],
            "1.  接收其他船只的 AIS 信号，解析后按标准 AIVDM数据格式传递给上位机。",
        )
        self.assertIn(requirement["source"]["text"], source_text)

    def test_every_function_has_upstream_requirement(self):
        incoming = {
            record["to_id"]
            for record in self.records
            if record["record_type"] == "relation"
            and record["relation_type"] == "realized_by"
        }

        self.assertTrue(
            {f"FUN-{index:03d}" for index in range(1, 9)}.issubset(incoming)
        )


class TraceabilityValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build_initial_records()

    def test_duplicate_id_is_rejected(self):
        duplicate = [*self.records, dict(self.records[0])]

        with self.assertRaisesRegex(TraceabilityError, "重复编号"):
            validate_records(duplicate)

    def test_unknown_relation_endpoint_is_rejected(self):
        changed = [dict(record) for record in self.records]
        relation = next(
            record for record in changed if record["record_type"] == "relation"
        )
        relation["to_id"] = "FUN-999"

        with self.assertRaisesRegex(TraceabilityError, "to_id 不存在"):
            validate_records(changed)

    def test_design_without_requirement_is_rejected(self):
        changed = [
            record
            for record in self.records
            if not (
                record["record_type"] == "relation"
                and record["to_id"] == "FUN-008"
            )
        ]

        with self.assertRaisesRegex(TraceabilityError, "FUN-008"):
            validate_records(changed)

    def test_context_returns_filtered_records_and_relations(self):
        context = build_context(
            self.records,
            stage="function-design",
            query="AIS 信息接收",
            depth=1,
        )
        object_ids = {record["id"] for record in context["objects"]}

        self.assertIn("FUN-003", object_ids)
        self.assertIn("REQ-FUN-001", object_ids)
        self.assertTrue(context["relations"])

    def test_derived_from_is_traversed_from_source_to_derived_object(self):
        source = next(
            record["source"]
            for record in self.records
            if record.get("id") == "REQ-DEL-003"
        )
        derived_relation = {
            "record_type": "relation",
            "schema_version": 1,
            "id": "REL-9999",
            "relation_type": "derived_from",
            "from_id": "REQ-DEL-004",
            "to_id": "REQ-DEL-003",
            "source": source,
            "status": "active",
        }
        objects, relations = _active_graph([*self.records, derived_relation])
        outgoing, incoming = _semantic_adjacency(relations)

        self.assertIn("REQ-DEL-004", outgoing["REQ-DEL-003"])
        self.assertIn("REQ-DEL-003", incoming["REQ-DEL-004"])

    def test_audit_does_not_mark_requirement_with_derived_children_as_orphan(self):
        source = next(
            record["source"]
            for record in self.records
            if record.get("id") == "REQ-DEL-003"
        )
        derived_relation = {
            "record_type": "relation",
            "schema_version": 1,
            "id": "REL-9999",
            "relation_type": "derived_from",
            "from_id": "REQ-DEL-004",
            "to_id": "REQ-DEL-003",
            "source": source,
            "status": "active",
        }
        report = audit_records([*self.records, derived_relation])

        self.assertNotIn("REQ-DEL-003", report["orphan_requirements"])


class TraceabilityDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build_initial_records()
        cls.source = next(
            record["source"]
            for record in cls.records
            if record.get("id") == "REQ-PER-001"
        )

    def _delta(self):
        return {
            "target_kind": "non_word",
            "validation": {"content_validated": True},
            "objects": [
                {
                    "temp_id": "@performance",
                    "object_type": "PER",
                    "name": "AIS信号监听范围性能设计",
                    "source": self.source,
                }
            ],
            "relations": [
                {
                    "relation_type": "realized_by",
                    "from_id": "REQ-PER-001",
                    "to_id": "@performance",
                    "source": self.source,
                }
            ],
        }

    def test_delta_allocates_object_and_relation_ids(self):
        prospective = apply_delta_to_records(
            self.records,
            self._delta(),
            now="2026-07-29T01:00:00+00:00",
        )
        validate_records(prospective)

        self.assertTrue(
            any(record.get("id") == "PER-001" for record in prospective)
        )
        self.assertTrue(
            any(
                record.get("record_type") == "relation"
                and record.get("to_id") == "PER-001"
                for record in prospective
            )
        )

    def test_word_delta_requires_qa_gates(self):
        delta = self._delta()
        delta["target_kind"] = "word"

        with self.assertRaisesRegex(TraceabilityError, "结构审计"):
            apply_delta_to_records(self.records, delta)

    def test_export_failure_keeps_registry_unchanged(self):
        temp_dir = Path(tempfile.mkdtemp(prefix="ais_trace_test_"))
        registry_path = temp_dir / "registry.jsonl"
        report_path = temp_dir / DEFAULT_REPORT_PATH.name
        lock_path = registry_path.with_suffix(".jsonl.lock")
        registry_path.write_text(
            serialize_records(self.records),
            encoding="utf-8",
            newline="\n",
        )
        original = registry_path.read_bytes()

        def fail_export(_registry: Path, _report: Path) -> None:
            raise TraceabilityError("模拟导出失败")

        try:
            with self.assertRaisesRegex(TraceabilityError, "模拟导出失败"):
                commit_delta(
                    registry_path,
                    report_path,
                    self._delta(),
                    exporter=fail_export,
                )
            self.assertEqual(registry_path.read_bytes(), original)
            self.assertFalse(report_path.exists())
        finally:
            for path in (lock_path, report_path, registry_path):
                if path.exists():
                    path.unlink()
            os.rmdir(temp_dir)


if __name__ == "__main__":
    unittest.main()
