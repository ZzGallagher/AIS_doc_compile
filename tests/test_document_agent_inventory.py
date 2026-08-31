from __future__ import annotations

import json
from pathlib import Path
import zipfile

from tools.document_agent.inventory import InventoryPaths, build_inventory


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _write_docx(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W_NS}"><w:body>{body}</w:body></w:document>',
        )


def _block_sdt(tag: str, *, plain_text: bool = False) -> str:
    control_type = "<w:text/>" if plain_text else ""
    return (
        "<w:sdt><w:sdtPr>"
        f'<w:tag w:val="{tag}"/>{control_type}'
        "</w:sdtPr><w:sdtContent><w:p/></w:sdtContent></w:sdt>"
    )


def _toc_sdt() -> str:
    return (
        "<w:sdt><w:sdtPr><w:docPartObj>"
        '<w:docPartGallery w:val="Table of Contents"/><w:docPartUnique/>'
        "</w:docPartObj></w:sdtPr><w:sdtContent><w:p/></w:sdtContent></w:sdt>"
    )


def test_inventory_writes_five_reports_and_preserves_inputs(tmp_path: Path) -> None:
    template_root = tmp_path / "output"
    prompt_root = tmp_path / "docs_spec"
    component_root = tmp_path / "config"
    output_dir = tmp_path / "process" / "document_agent_inventory"
    template_root.mkdir()
    prompt_root.mkdir()
    component_root.mkdir()

    template = template_root / "document.docx"
    _write_docx(
        template,
        _block_sdt("architecture_composition")
        + _block_sdt("plain_field", plain_text=True),
    )
    prompt = prompt_root / "architecture_composition_prompt.md"
    prompt.write_text("# 架构组成\n", encoding="utf-8")
    (prompt_root / "LLM多段正文Markdown生成全局约束.md").write_text(
        "# 不是 Prompt\n", encoding="utf-8"
    )
    component = component_root / "architecture_composition.md"
    component.write_text("人工组件", encoding="utf-8")
    traceability = component_root / "traceability"
    traceability.mkdir()
    (traceability / "ignored.md").write_text("忽略", encoding="utf-8")

    original_template = template.read_bytes()
    result = build_inventory(
        InventoryPaths(
            project_root=tmp_path,
            template_root=template_root,
            prompt_root=prompt_root,
            component_root=component_root,
            output_dir=output_dir,
        )
    )

    assert template.read_bytes() == original_template
    assert result["summary"] == {
        "templates": 1,
        "tagged_controls": 2,
        "prompts": 1,
        "components": 1,
        "unresolved": 1,
        "scan_errors": 0,
    }
    assert {path.name for path in output_dir.iterdir()} == {
        "templates.json",
        "tags.json",
        "prompts.json",
        "components.json",
        "untagged_content_controls.json",
        "unresolved_mappings.json",
    }

    tags = json.loads((output_dir / "tags.json").read_text(encoding="utf-8"))
    controls = tags["files"][0]["controls"]
    assert controls[0]["control_type"] == "rich_text"
    assert controls[0]["placement"] == "block"
    assert controls[0]["markdown_fillable"] is True
    assert controls[1]["control_type"] == "plain_text"
    assert controls[1]["markdown_fillable"] is False

    untagged = json.loads(
        (output_dir / "untagged_content_controls.json").read_text(encoding="utf-8")
    )
    assert untagged["count"] == 0
    assert untagged["system_control_count"] == 0

    unresolved = json.loads(
        (output_dir / "unresolved_mappings.json").read_text(encoding="utf-8")
    )
    assert unresolved["items"][0]["match_key"] == "plain_field"
    assert unresolved["items"][0]["reasons"] == ["tag_without_exact_asset"]


def test_inventory_reports_duplicate_tags_and_orphan_prompt(tmp_path: Path) -> None:
    template_root = tmp_path / "output"
    prompt_root = tmp_path / "docs_spec"
    component_root = tmp_path / "config"
    output_dir = tmp_path / "inventory"
    template_root.mkdir()
    prompt_root.mkdir()
    component_root.mkdir()

    _write_docx(
        template_root / "duplicate.docx",
        _block_sdt("duplicate") + _block_sdt("duplicate"),
    )
    (prompt_root / "orphan_prompt.md").write_text("# 未使用\n", encoding="utf-8")

    result = build_inventory(
        InventoryPaths(
            project_root=tmp_path,
            template_root=template_root,
            prompt_root=prompt_root,
            component_root=component_root,
            output_dir=output_dir,
        )
    )

    issues = result["outputs"]["unresolved_mappings.json"]["items"]
    tag_issue = next(item for item in issues if item["issue"] == "tag_mapping_unresolved")
    assert tag_issue["reasons"] == ["tag_without_exact_asset"]
    assert any(item["issue"] == "prompt_without_exact_tag" for item in issues)


def test_inventory_recognizes_untagged_toc_as_system_control(tmp_path: Path) -> None:
    template_root = tmp_path / "output"
    prompt_root = tmp_path / "docs_spec"
    component_root = tmp_path / "config"
    output_dir = tmp_path / "inventory"
    template_root.mkdir()
    prompt_root.mkdir()
    component_root.mkdir()
    _write_docx(template_root / "toc.docx", _toc_sdt())

    result = build_inventory(
        InventoryPaths(
            project_root=tmp_path,
            template_root=template_root,
            prompt_root=prompt_root,
            component_root=component_root,
            output_dir=output_dir,
        )
    )

    assert result["summary"]["unresolved"] == 0
    file_record = result["outputs"]["tags.json"]["files"][0]
    assert file_record["untagged_content_control_count"] == 1
    assert file_record["system_content_control_count"] == 1
    assert file_record["controls"][0]["system_role"] == "table_of_contents"
    assert file_record["controls"][0]["document_part_gallery"] == "Table of Contents"
