from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from tools.word_template_inserter.controls import find_content_control_by_tag
from tools.word_template_inserter.cli import main
from tools.word_template_inserter.profiles.requirements import fill_requirements
from tools.word_template_inserter.numbering import set_paragraph_numbering
from tools.word_template_inserter.word import fill_word


def append_content_control(document, tag: str, *, plain_text: bool = False):
    control = OxmlElement("w:sdt")
    properties = OxmlElement("w:sdtPr")
    tag_element = OxmlElement("w:tag")
    tag_element.set(qn("w:val"), tag)
    properties.append(tag_element)
    if plain_text:
        properties.append(OxmlElement("w:text"))
    control.append(properties)
    content = OxmlElement("w:sdtContent")
    paragraph = OxmlElement("w:p")
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "单击此处输入文字"
    run.append(text)
    paragraph.append(run)
    content.append(paragraph)
    control.append(content)

    body = document._element.body
    section = body.find(qn("w:sectPr"))
    if section is None:
        body.append(control)
    else:
        section.addprevious(control)
    return control


def decimal_numbering_id(document) -> int:
    numbering = document.part.numbering_part.element
    abstracts = {
        item.get(qn("w:abstractNumId")): item
        for item in numbering.findall(qn("w:abstractNum"))
    }
    for num in numbering.findall(qn("w:num")):
        reference = num.find(qn("w:abstractNumId"))
        abstract = (
            abstracts.get(reference.get(qn("w:val")))
            if reference is not None
            else None
        )
        if abstract is None:
            continue
        level = next(
            (
                item
                for item in abstract.findall(qn("w:lvl"))
                if item.get(qn("w:ilvl")) == "0"
            ),
            None,
        )
        number_format = level.find(qn("w:numFmt")) if level is not None else None
        if (
            number_format is not None
            and number_format.get(qn("w:val")) == "decimal"
        ):
            return int(num.get(qn("w:numId")))
    raise AssertionError("测试文档缺少十进制编号定义")


class WordMaterialTests(unittest.TestCase):
    def _paths(self, directory: str):
        root = Path(directory)
        return (
            root / "template.docx",
            root / "material.docx",
            root / "output.docx",
        )

    def test_pure_body_text_is_copied_directly(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)

            material = Document()
            first = material.add_paragraph(style="Normal")
            first.add_run("第一段")
            emphasized = first.add_run("人工文字")
            emphasized.bold = True
            material.add_paragraph("第二段", style="Normal")
            material.save(material_path)

            summary = fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="body_slot",
            )

            self.assertEqual("word", summary.material_type)
            self.assertEqual("text", summary.material_kind)
            self.assertEqual(2, summary.blocks)
            output = Document(output_path)
            control = find_content_control_by_tag(output, "body_slot")
            paragraphs = list(control.iter(qn("w:p")))
            self.assertEqual(
                ["第一段人工文字", "第二段"],
                [
                    "".join(node.text or "" for node in p.iter(qn("w:t")))
                    for p in paragraphs
                ],
            )
            bold = paragraphs[0].find(
                qn("w:r") + "/" + qn("w:rPr") + "/" + qn("w:b")
            )
            self.assertIsNotNone(bold)

    def test_pure_table_is_copied_directly(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "table_slot")
            template.save(template_path)

            material = Document()
            table = material.add_table(rows=2, cols=2)
            table.style = "Table Grid"
            table.cell(0, 0).text = "名称"
            table.cell(0, 1).text = "内容"
            table.cell(1, 0).text = "设备"
            table.cell(1, 1).text = "人工提供"
            material.save(material_path)

            summary = fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="table_slot",
            )

            self.assertEqual("table", summary.material_kind)
            self.assertEqual(1, summary.tables)
            output = Document(output_path)
            control = find_content_control_by_tag(output, "table_slot")
            self.assertEqual(1, len(list(control.iter(qn("w:tbl")))))
            self.assertIn(
                "人工提供",
                "".join(node.text or "" for node in control.iter(qn("w:t"))),
            )

    def test_table_numbering_is_migrated_and_bookmarks_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "table_slot")
            template.save(template_path)

            material = Document()
            source_num_id = decimal_numbering_id(material)
            table = material.add_table(rows=3, cols=2)
            table.style = "Table Grid"
            table.cell(0, 0).text = "序号"
            table.cell(0, 1).text = "内容"
            for row_index, value in enumerate(("第一项", "第二项"), start=1):
                paragraph = table.cell(row_index, 0).paragraphs[0]
                set_paragraph_numbering(paragraph, source_num_id)
                table.cell(row_index, 1).text = value

            header = table.cell(0, 0).paragraphs[0]._p
            bookmark_start = OxmlElement("w:bookmarkStart")
            bookmark_start.set(qn("w:id"), "0")
            bookmark_start.set(qn("w:name"), "_TestBookmark")
            bookmark_end = OxmlElement("w:bookmarkEnd")
            bookmark_end.set(qn("w:id"), "0")
            header.insert(0, bookmark_start)
            header.append(bookmark_end)
            material.save(material_path)

            summary = fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="table_slot",
            )

            self.assertEqual(1, summary.numbering_instances)
            output = Document(output_path)
            control = find_content_control_by_tag(output, "table_slot")
            self.assertFalse(list(control.iter(qn("w:bookmarkStart"))))
            self.assertFalse(list(control.iter(qn("w:bookmarkEnd"))))
            output_num_ids = {
                int(item.get(qn("w:val")))
                for item in control.iter(qn("w:numId"))
            }
            self.assertEqual(1, len(output_num_ids))
            self.assertNotEqual({source_num_id}, output_num_ids)
            migrated_num_id = str(next(iter(output_num_ids)))
            matching = [
                item
                for item in output.part.numbering_part.element.findall(
                    qn("w:num")
                )
                if item.get(qn("w:numId")) == migrated_num_id
            ]
            self.assertEqual(1, len(matching))

            repeated_output = Path(directory) / "repeated.docx"
            fill_word(
                output_path,
                material_path,
                repeated_output,
                target_tag="table_slot",
            )
            repeated = Document(repeated_output)
            numbering = repeated.part.numbering_part.element
            imported_abstracts = [
                item
                for item in numbering.findall(qn("w:abstractNum"))
                if (
                    (name := item.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.material:"
                    )
                )
            ]
            self.assertEqual(1, len(imported_abstracts))
            imported_abstract_id = imported_abstracts[0].get(
                qn("w:abstractNumId")
            )
            imported_nums = [
                item
                for item in numbering.findall(qn("w:num"))
                if item.find(qn("w:abstractNumId")).get(qn("w:val"))
                == imported_abstract_id
            ]
            self.assertEqual(1, len(imported_nums))

    def test_mixed_word_material_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("正文", style="Normal")
            material.add_table(rows=1, cols=1).cell(0, 0).text = "表格"
            material.save(material_path)

            with self.assertRaisesRegex(ValueError, "不能同时包含"):
                fill_word(
                    template_path,
                    material_path,
                    output_path,
                    target_tag="body_slot",
                )
            self.assertFalse(output_path.exists())

    def test_heading_only_word_material_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("不是正文", style="Heading 1")
            material.save(material_path)

            with self.assertRaisesRegex(ValueError, "不能使用标题"):
                fill_word(
                    template_path,
                    material_path,
                    output_path,
                    target_tag="body_slot",
                )
            self.assertFalse(output_path.exists())

    def test_multiple_body_styles_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            template.styles.add_style("Alternate Body", WD_STYLE_TYPE.PARAGRAPH)
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.styles.add_style("Alternate Body", WD_STYLE_TYPE.PARAGRAPH)
            material.add_paragraph("正文一", style="Normal")
            material.add_paragraph("正文二", style="Alternate Body")
            material.save(material_path)

            with self.assertRaisesRegex(ValueError, "有且只能使用一种"):
                fill_word(
                    template_path,
                    material_path,
                    output_path,
                    target_tag="body_slot",
                )
            self.assertFalse(output_path.exists())

    def test_plain_text_content_control_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot", plain_text=True)
            template.save(template_path)
            material = Document()
            material.add_paragraph("正文", style="Normal")
            material.save(material_path)

            with self.assertRaisesRegex(ValueError, "不是适用的富文本"):
                fill_word(
                    template_path,
                    material_path,
                    output_path,
                    target_tag="body_slot",
                )
            self.assertFalse(output_path.exists())

    def test_unified_cli_auto_detects_word_material(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("人工正文", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main(
                    [
                        "fill",
                        str(template_path),
                        str(material_path),
                        str(output_path),
                        "--target-tag",
                        "body_slot",
                    ]
                )

            self.assertEqual(0, exit_code)
            self.assertIn('"material_type": "word"', stdout.getvalue())
            self.assertTrue(output_path.is_file())

    def test_unified_cli_fills_all_targets_with_all_materials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_a = root / "template_a.docx"
            template_b = root / "template_b.docx"
            material_a = root / "first_slot.docx"
            material_b = root / "second_slot.docx"
            for path in (template_a, template_b):
                template = Document()
                append_content_control(template, "first_slot")
                append_content_control(template, "second_slot")
                template.save(path)
            for path, text in ((material_a, "第一份"), (material_b, "第二份")):
                material = Document()
                material.add_paragraph(text, style="Normal")
                material.save(path)

            stdout = StringIO()
            with patch(
                "tools.word_template_inserter.cli.DEFAULT_OUTPUT_DIRECTORY",
                root / "output",
            ), redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    "--target-doc", str(template_a),
                    "--target-doc", str(template_b),
                    "--material-file", str(material_a),
                    "--material-file", str(material_b),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual(2, result["targets"])
            self.assertEqual(2, result["materials"])
            self.assertEqual(4, len(result["jobs"]))
            for path in (template_a, template_b):
                output = Document(path)
                first = find_content_control_by_tag(output, "first_slot")
                second = find_content_control_by_tag(output, "second_slot")
                self.assertIn("第一份", "".join(node.text or "" for node in first.iter(qn("w:t"))))
                self.assertIn("第二份", "".join(node.text or "" for node in second.iter(qn("w:t"))))

    def test_unified_cli_replaces_target_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "风险管理计划.docx"
            material_path = root / "material.docx"
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("人工正文", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main(
                    [
                        "fill",
                        str(template_path),
                        str(material_path),
                        "--target-tag",
                        "body_slot",
                    ]
                )

            self.assertEqual(0, exit_code)
            self.assertTrue(template_path.is_file())
            self.assertEqual(
                str(template_path.resolve()),
                json.loads(stdout.getvalue())["output"],
            )
            output = Document(template_path)
            control = find_content_control_by_tag(output, "body_slot")
            self.assertIn(
                "人工正文",
                "".join(node.text or "" for node in control.iter(qn("w:t"))),
            )

    def test_unified_cli_auto_detects_markdown_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            material_path = root / "material.md"
            output_path = root / "output.docx"
            template = Document()
            for style_name in ("标题_图", "标题_表", "表格文字"):
                template.styles.add_style(
                    style_name,
                    WD_STYLE_TYPE.PARAGRAPH,
                )
            append_content_control(template, "body_slot")
            template.save(template_path)
            material_path.write_text("LLM 生成的正文。\n", encoding="utf-8")

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main(
                    [
                        "fill",
                        str(template_path),
                        str(material_path),
                        str(output_path),
                        "--target-tag",
                        "body_slot",
                    ]
                )

            self.assertEqual(0, exit_code)
            self.assertIn('"material_type": "markdown"', stdout.getvalue())
            output = Document(output_path)
            control = find_content_control_by_tag(output, "body_slot")
            self.assertIn(
                "LLM 生成的正文。",
                "".join(node.text or "" for node in control.iter(qn("w:t"))),
            )

    def test_legacy_requirements_markdown_path_is_disabled(self):
        with self.assertRaisesRegex(RuntimeError, "已停用"):
            fill_requirements(
                Path("template.docx"),
                Path("requirements.md"),
                Path("output.docx"),
                skill_root=Path("documents-skill"),
            )


if __name__ == "__main__":
    unittest.main()
