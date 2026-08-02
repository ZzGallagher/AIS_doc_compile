from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from tools.word_template_inserter.controls import (
    find_content_control_by_tag,
    find_content_controls_by_tag,
)
from tools.word_template_inserter.cli import main
from tools.word_template_inserter.gui import WordTemplateInserterApp
from tools.word_template_inserter.profiles.requirements import fill_requirements
from tools.word_template_inserter.numbering import set_paragraph_numbering
from tools.word_template_inserter.word import fill_word
from tools.word_template_inserter.service import (
    FillRequest,
    execute_fill,
    preview_fill,
)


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
    def test_gui_batch_request_rejects_empty_target_list_before_preview(self):
        class Value:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

        class EmptyListbox:
            def size(self):
                return 0

            def get(self, *_args):
                self.get_called = True
                return ()

        class EmptyTree:
            def get_children(self):
                return ()

        app = object.__new__(WordTemplateInserterApp)
        app.output_enabled = Value(False)
        app.output_dir = Value("")
        app.mode = Value("batch")
        app.overwrite = Value(False)
        app.batch_targets = EmptyListbox()
        app.batch_materials = EmptyTree()

        with self.assertRaisesRegex(ValueError, "至少需要一个目标 Word 文档"):
            app._build_request()

    def test_gui_batch_request_rejects_empty_material_mapping_before_preview(self):
        class Value:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

        class TargetListbox:
            def size(self):
                return 1

            def get(self, *_args):
                return ("target.docx",)

        class EmptyTree:
            def get_children(self):
                return ()

        app = object.__new__(WordTemplateInserterApp)
        app.output_enabled = Value(False)
        app.output_dir = Value("")
        app.mode = Value("batch")
        app.overwrite = Value(False)
        app.batch_targets = TargetListbox()
        app.batch_materials = EmptyTree()

        with self.assertRaisesRegex(ValueError, "至少需要一个材料文件及 Tag 映射"):
            app._build_request()

    def test_gui_rejects_missing_required_inputs_before_preview(self):
        class Value:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

        app = object.__new__(WordTemplateInserterApp)
        app.output_enabled = Value(False)
        app.output_dir = Value("")
        app.overwrite = Value(False)
        app.single_target = Value("")
        app.single_material = Value("material.md")
        app.single_tag = Value("")
        app.directory_path = Value("")
        app.directory_material = Value("material.md")
        app.directory_tag = Value("")

        app.mode = Value("single")
        with self.assertRaisesRegex(ValueError, "单文件填充至少需要一个目标"):
            app._build_request()

        app.single_target = Value("target.docx")
        app.single_material = Value("")
        with self.assertRaisesRegex(ValueError, "单文件填充至少需要一个材料文件"):
            app._build_request()

        app.mode = Value("directory")
        app.directory_path = Value("")
        with self.assertRaisesRegex(ValueError, "目录自动检索至少需要一个目标目录"):
            app._build_request()

        app.directory_path = Value("targets")
        app.directory_material = Value("")
        with self.assertRaisesRegex(ValueError, "目录自动检索至少需要一个材料文件"):
            app._build_request()

        app.mode = Value("single")
        app.single_material = Value("material.md")
        app.output_enabled = Value(True)
        with self.assertRaisesRegex(ValueError, "指定输出目录"):
            app._build_request()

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

    def test_style_ids_are_remapped_by_style_name(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            target_body = template.styles.add_style(
                "Material Body", WD_STYLE_TYPE.PARAGRAPH
            )
            target_body._element.set(qn("w:styleId"), "targetBody")
            target_character = template.styles.add_style(
                "Material Character", WD_STYLE_TYPE.CHARACTER
            )
            target_character._element.set(qn("w:styleId"), "targetChar")
            append_content_control(template, "body_slot")
            template.save(template_path)

            material = Document()
            source_body = material.styles.add_style(
                "Material Body", WD_STYLE_TYPE.PARAGRAPH
            )
            source_body._element.set(qn("w:styleId"), "sourceBody")
            source_character = material.styles.add_style(
                "Material Character", WD_STYLE_TYPE.CHARACTER
            )
            source_character._element.set(qn("w:styleId"), "sourceChar")
            paragraph = material.add_paragraph("原始样式正文", style=source_body)
            run = paragraph.add_run("字符样式")
            run.style = source_character
            material.save(material_path)

            fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="body_slot",
            )

            output = Document(output_path)
            control = find_content_control_by_tag(output, "body_slot")
            paragraph_xml = next(control.iter(qn("w:p")))
            p_style = paragraph_xml.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            r_style = paragraph_xml.find(
                qn("w:r") + "/" + qn("w:rPr") + "/" + qn("w:rStyle")
            )
            self.assertEqual("targetBody", p_style.get(qn("w:val")))
            self.assertEqual("targetChar", r_style.get(qn("w:val")))

    def test_implicit_normal_style_is_materialized_and_remapped(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            template.styles["Normal"]._element.set(qn("w:styleId"), "targetNormal")
            append_content_control(template, "body_slot")
            template.save(template_path)

            material = Document()
            material.styles["Normal"]._element.set(qn("w:styleId"), "sourceNormal")
            material.add_paragraph("未显式指定样式的正文")
            material.save(material_path)

            fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="body_slot",
            )

            output = Document(output_path)
            control = find_content_control_by_tag(output, "body_slot")
            paragraph_xml = next(control.iter(qn("w:p")))
            p_style = paragraph_xml.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            self.assertEqual("targetNormal", p_style.get(qn("w:val")))

    def test_missing_same_named_style_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)

            material = Document()
            material_style = material.styles.add_style(
                "Material Only", WD_STYLE_TYPE.PARAGRAPH
            )
            material.add_paragraph("需要目标样式", style=material_style)
            material.save(material_path)

            with self.assertRaisesRegex(ValueError, "Material Only"):
                fill_word(
                    template_path,
                    material_path,
                    output_path,
                    target_tag="body_slot",
                )
            self.assertFalse(output_path.exists())

    def test_table_and_cell_styles_are_remapped_by_style_name(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            target_table = template.styles.add_style(
                "Material Table", WD_STYLE_TYPE.TABLE
            )
            target_table._element.set(qn("w:styleId"), "targetTable")
            target_cell = template.styles.add_style(
                "Material Cell", WD_STYLE_TYPE.PARAGRAPH
            )
            target_cell._element.set(qn("w:styleId"), "targetCell")
            append_content_control(template, "table_slot")
            template.save(template_path)

            material = Document()
            source_table = material.styles.add_style(
                "Material Table", WD_STYLE_TYPE.TABLE
            )
            source_table._element.set(qn("w:styleId"), "sourceTable")
            source_cell = material.styles.add_style(
                "Material Cell", WD_STYLE_TYPE.PARAGRAPH
            )
            source_cell._element.set(qn("w:styleId"), "sourceCell")
            table = material.add_table(rows=1, cols=1)
            table.style = source_table.name
            table.cell(0, 0).paragraphs[0].style = source_cell
            table.cell(0, 0).text = "表格样式正文"
            table.cell(0, 0).paragraphs[0].style = source_cell
            material.save(material_path)

            fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="table_slot",
            )

            output = Document(output_path)
            control = find_content_control_by_tag(output, "table_slot")
            table_xml = next(control.iter(qn("w:tbl")))
            tbl_style = table_xml.find(qn("w:tblPr") + "/" + qn("w:tblStyle"))
            cell_p = next(table_xml.iter(qn("w:p")))
            cell_style = cell_p.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            self.assertEqual("targetTable", tbl_style.get(qn("w:val")))
            self.assertEqual("targetCell", cell_style.get(qn("w:val")))

    def test_numbering_style_links_are_remapped_by_style_name(self):
        with tempfile.TemporaryDirectory() as directory:
            template_path, material_path, output_path = self._paths(directory)
            template = Document()
            target_style = template.styles.add_style(
                "Numbering Link", WD_STYLE_TYPE.PARAGRAPH
            )
            target_style._element.set(qn("w:styleId"), "targetNumbering")
            append_content_control(template, "table_slot")
            template.save(template_path)

            material = Document()
            source_style = material.styles.add_style(
                "Numbering Link", WD_STYLE_TYPE.PARAGRAPH
            )
            source_style._element.set(qn("w:styleId"), "sourceNumbering")
            source_num_id = decimal_numbering_id(material)
            numbering = material.part.numbering_part.element
            num = next(
                item
                for item in numbering.findall(qn("w:num"))
                if item.get(qn("w:numId")) == str(source_num_id)
            )
            abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
            abstract = next(
                item
                for item in numbering.findall(qn("w:abstractNum"))
                if item.get(qn("w:abstractNumId")) == abstract_id
            )
            level = next(
                item
                for item in abstract.findall(qn("w:lvl"))
                if item.get(qn("w:ilvl")) == "0"
            )
            style_link = OxmlElement("w:pStyle")
            style_link.set(qn("w:val"), "sourceNumbering")
            level.insert(0, style_link)

            table = material.add_table(rows=1, cols=1)
            paragraph = table.cell(0, 0).paragraphs[0]
            paragraph.add_run("带编号表格内容")
            set_paragraph_numbering(paragraph, source_num_id)
            material.save(material_path)

            fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="table_slot",
            )

            output = Document(output_path)
            imported = [
                item
                for item in output.part.numbering_part.element.findall(
                    qn("w:abstractNum")
                )
                if (
                    (name := item.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.material:"
                    )
                )
            ]
            self.assertEqual(1, len(imported))
            output_style_link = imported[0].find(
                qn("w:lvl") + "/" + qn("w:pStyle")
            )
            self.assertEqual(
                "targetNumbering",
                output_style_link.get(qn("w:val")),
            )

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

    def test_unified_cli_resolves_omitted_input_suffixes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            material_path = root / "body_slot.docx"
            output_path = root / "filled.docx"
            template = Document()
            for style_name in ("标题_图", "标题_表", "表格文字"):
                template.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("suffix-free input", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    str(root / "template"),
                    str(root / "body_slot"),
                    str(output_path),
                    "--target-tag",
                    "body_slot",
                ])

            self.assertEqual(0, exit_code)
            self.assertTrue(output_path.is_file())
            output = Document(output_path)
            control = find_content_control_by_tag(output, "body_slot")
            self.assertIn(
                "suffix-free input",
                "".join(node.text or "" for node in control.iter(qn("w:t"))),
            )

    def test_unified_cli_resolves_suffixes_for_dotted_basenames(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "8.RSC1.AIS.report.docx"
            material_path = root / "risk.section.docx"
            output_path = root / "filled.docx"
            template = Document()
            append_content_control(template, "risk.section")
            template.save(template_path)
            material = Document()
            material.add_paragraph("dotted basename", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    str(root / "8.RSC1.AIS.report"),
                    str(root / "risk.section"),
                    str(output_path),
                ])

            self.assertEqual(0, exit_code)
            output = Document(output_path)
            control = find_content_control_by_tag(output, "risk.section")
            self.assertIn(
                "dotted basename",
                "".join(node.text or "" for node in control.iter(qn("w:t"))),
            )

    def test_unified_cli_skips_ambiguous_basename_and_reports_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            template = Document()
            append_content_control(template, "body_slot")
            template.save(template_path)
            material = Document()
            material.add_paragraph("ambiguous", style="Normal")
            material.save(root / "body_slot.docx")
            (root / "body_slot.md").write_text("ambiguous", encoding="utf-8")

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    str(root / "template"),
                    str(root / "body_slot"),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual(1, result["targets"])
            self.assertEqual(0, result["materials"])
            self.assertEqual(1, len(result["skipped_duplicates"]))
            self.assertIn("跳过重名文件", stderr.getvalue())
            self.assertIn("body_slot.docx", stderr.getvalue())
            self.assertIn("body_slot.md", stderr.getvalue())

    def test_unified_cli_skips_duplicate_material_stem_and_runs_other_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            template = Document()
            append_content_control(template, "first_slot")
            append_content_control(template, "second_slot")
            template.save(template_path)

            duplicate_material = Document()
            duplicate_material.add_paragraph("should be skipped", style="Normal")
            duplicate_material.save(root / "first_slot.docx")
            (root / "first_slot.md").write_text("should be skipped", encoding="utf-8")
            valid = Document()
            valid.add_paragraph("still runs", style="Normal")
            valid.save(root / "second_slot.docx")

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    "--target-doc",
                    str(root / "template"),
                    "--material-file",
                    str(root / "first_slot.docx"),
                    "--material-file",
                    str(root / "first_slot.md"),
                    "--material-file",
                    str(root / "second_slot"),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual(1, result["targets"])
            self.assertEqual(1, result["materials"])
            self.assertEqual(1, len(result["jobs"]))
            self.assertTrue(result["skipped_duplicates"])
            output = Document(template_path)
            second = find_content_control_by_tag(output, "second_slot")
            self.assertIn(
                "still runs",
                "".join(node.text or "" for node in second.iter(qn("w:t"))),
            )
            self.assertIn("first_slot.docx", stderr.getvalue())
            self.assertIn("first_slot.md", stderr.getvalue())

    def test_word_material_fills_all_duplicate_tag_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            material_path = root / "review_list.docx"
            output_path = root / "output.docx"
            template = Document()
            append_content_control(template, "review_list")
            append_content_control(template, "review_list")
            template.save(template_path)
            material = Document()
            material.add_paragraph("same content in every control", style="Normal")
            material.save(material_path)

            fill_word(
                template_path,
                material_path,
                output_path,
                target_tag="review_list",
                all_matches=True,
            )
            output = Document(output_path)
            controls = find_content_controls_by_tag(output, "review_list")
            self.assertEqual(2, len(controls))
            for control in controls:
                self.assertIn(
                    "same content in every control",
                    "".join(node.text or "" for node in control.iter(qn("w:t"))),
                )

    def test_markdown_fills_all_duplicate_tag_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            material_path = root / "body_slot.md"
            output_path = root / "output.docx"
            template = Document()
            for style_name in ("Figure Caption", "Table Caption", "Table Text"):
                template.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)
            append_content_control(template, "body_slot")
            append_content_control(template, "body_slot")
            template.save(template_path)
            material_path.write_text("markdown in every control\n", encoding="utf-8")

            from tools.word_template_inserter.profiles.generic import fill_generic

            fill_generic(
                template_path,
                material_path,
                output_path,
                target_tag="body_slot",
                figure_caption_style="Figure Caption",
                table_caption_style="Table Caption",
                table_cell_style="Table Text",
                all_matches=True,
            )
            output = Document(output_path)
            controls = find_content_controls_by_tag(output, "body_slot")
            self.assertEqual(2, len(controls))
            for control in controls:
                self.assertIn(
                    "markdown in every control",
                    "".join(node.text or "" for node in control.iter(qn("w:t"))),
                )

    def test_markdown_table_cell_bold_markers_create_bold_runs_only_in_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template_path = root / "template.docx"
            material_path = root / "table.md"
            output_path = root / "output.docx"
            template = Document()
            for style_name in ("Figure Caption", "Table Caption", "Table Text"):
                template.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)
            append_content_control(template, "table_slot")
            template.save(template_path)
            material_path.write_text(
                "正文 **不应解析**\n\n"
                "| 普通表头 | **加粗表头** | 混合 |\n"
                "|---|---|---|\n"
                "| 普通内容 | 前 **加粗内容** 后 | **第一** 和 **第二** |\n"
                "| 未闭合 **标记 | **** | 结束 |\n",
                encoding="utf-8",
            )

            from tools.word_template_inserter.profiles.generic import fill_generic

            fill_generic(
                template_path,
                material_path,
                output_path,
                target_tag="table_slot",
                figure_caption_style="Figure Caption",
                table_caption_style="Table Caption",
                table_cell_style="Table Text",
            )

            output = Document(output_path)
            control = find_content_control_by_tag(output, "table_slot")
            self.assertIn("正文 **不应解析**", "".join(
                node.text or "" for node in control.iter(qn("w:t"))
            ))
            table = next(control.iter(qn("w:tbl")))
            table_rows = table.findall(qn("w:tr"))
            header_bold = table_rows[0].findall(qn("w:tc"))[1]
            header_runs = list(header_bold.iter(qn("w:r")))
            self.assertEqual(["加粗表头"], [
                "".join(node.text or "" for node in run.iter(qn("w:t")))
                for run in header_runs
            ])
            self.assertIsNotNone(header_runs[0].find(qn("w:rPr")))
            self.assertIsNotNone(header_runs[0].find("./" + qn("w:rPr") + "/" + qn("w:b")))
            ordinary_header = table_rows[0].findall(qn("w:tc"))[0]
            ordinary_header_run = next(ordinary_header.iter(qn("w:r")))
            self.assertIsNone(
                ordinary_header_run.find("./" + qn("w:rPr") + "/" + qn("w:b"))
            )

            mixed = table_rows[1].findall(qn("w:tc"))[1]
            mixed_runs = list(mixed.iter(qn("w:r")))
            self.assertEqual(
                ["前 ", "加粗内容", " 后"],
                ["".join(node.text or "" for node in run.iter(qn("w:t"))) for run in mixed_runs],
            )
            self.assertIsNone(mixed_runs[0].find("./" + qn("w:rPr") + "/" + qn("w:b")))
            self.assertIsNotNone(mixed_runs[1].find("./" + qn("w:rPr") + "/" + qn("w:b")))
            self.assertIsNone(mixed_runs[2].find("./" + qn("w:rPr") + "/" + qn("w:b")))

            multiple = table_rows[1].findall(qn("w:tc"))[2]
            self.assertEqual(
                "第一 和 第二",
                "".join(node.text or "" for node in multiple.iter(qn("w:t"))),
            )
            bold_texts = [
                "".join(node.text or "" for node in run.iter(qn("w:t")))
                for run in multiple.iter(qn("w:r"))
                if run.find("./" + qn("w:rPr") + "/" + qn("w:b")) is not None
            ]
            self.assertEqual(["第一", "第二"], bold_texts)

            unmatched = table_rows[2].findall(qn("w:tc"))[0]
            self.assertEqual(
                "未闭合 **标记",
                "".join(node.text or "" for node in unmatched.iter(qn("w:t"))),
            )
            empty_marker = table_rows[2].findall(qn("w:tc"))[1]
            self.assertEqual(
                "****",
                "".join(node.text or "" for node in empty_marker.iter(qn("w:t"))),
            )

    def test_unified_cli_matches_materials_per_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_a = root / "quality.docx"
            target_b = root / "software.docx"
            for path, tags in (
                (target_a, ("review_list",)),
                (target_b, ("review_list", "second_slot")),
            ):
                document = Document()
                for tag in tags:
                    append_content_control(document, tag)
                if path == target_a:
                    empty_control = append_content_control(document, "unused_slot")
                    for text in empty_control.iter(qn("w:t")):
                        text.text = ""
                    empty_control.find(qn("w:sdtPr")).append(
                        OxmlElement("w:showingPlcHdr")
                    )
                document.save(path)
            for name, text in (
                ("review_list.docx", "review material"),
                ("second_slot.docx", "second material"),
            ):
                material = Document()
                material.add_paragraph(text, style="Normal")
                material.save(root / name)

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    "--target-doc", str(root / "quality"),
                    "--target-doc", str(root / "software"),
                    "--material-file", str(root / "review_list"),
                    "--material-file", str(root / "second_slot"),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            reports = {
                Path(item["target"]).name: item
                for item in result["target_reports"]
            }
            self.assertEqual(["review_list"], [
                item["tag"] for item in reports["quality.docx"]["filled"]
            ])
            self.assertEqual(["second_slot"], [
                item["tag"] for item in reports["quality.docx"]["unmatched_materials"]
            ])
            self.assertEqual(
                [{"tag": "unused_slot", "control_count": 1}],
                reports["quality.docx"]["empty_tag_controls"],
            )
            self.assertEqual([], reports["software.docx"]["empty_tag_controls"])
            self.assertEqual(
                {"review_list", "second_slot"},
                {item["tag"] for item in reports["software.docx"]["filled"]},
            )
            human_report = stderr.getvalue()
            self.assertIn("quality.docx", human_report)
            self.assertIn("插入成功 1 个", human_report)
            self.assertIn("未找到 1 个", human_report)
            self.assertIn("unused_slot", human_report)
            self.assertIn("second_slot.docx", human_report)
            self.assertIn("software.docx", human_report)
            quality = Document(target_a)
            self.assertIn(
                "review material",
                "".join(
                    node.text or ""
                    for node in find_content_control_by_tag(quality, "review_list").iter(qn("w:t"))
                ),
            )

    def test_directory_mode_recursively_fills_only_matching_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            material_path = root / "review_list.docx"
            matching_root = root / "matching.docx"
            matching_nested = nested / "matching_nested.docx"
            unmatched = nested / "unmatched.docx"
            temporary_word = root / "~$locked.docx"

            for path in (matching_root, matching_nested):
                document = Document()
                append_content_control(document, "review_list")
                append_content_control(document, "review_list")
                document.save(path)
            document = Document()
            append_content_control(document, "other_tag")
            document.save(unmatched)
            material = Document()
            material.add_paragraph("directory material", style="Normal")
            material.save(material_path)
            temporary_word.write_bytes(matching_root.read_bytes())

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    "--target-dir", str(root),
                    "--material-file", str(material_path),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual("directory", result["mode"])
            self.assertEqual(3, result["scanned_count"])
            self.assertEqual(2, result["modified_count"])
            self.assertEqual(1, result["unmatched_count"])
            self.assertEqual(0, result["failed_count"])
            self.assertEqual(2, len(result["modified_targets"]))
            self.assertIn("matching.docx", stderr.getvalue())
            self.assertIn("matching_nested.docx", stderr.getvalue())
            self.assertNotIn("unmatched.docx（", stderr.getvalue())
            for path in (matching_root, matching_nested):
                output = Document(path)
                controls = find_content_controls_by_tag(output, "review_list")
                self.assertEqual(2, len(controls))
                for control in controls:
                    self.assertIn(
                        "directory material",
                        "".join(node.text or "" for node in control.iter(qn("w:t"))),
                    )

    def test_directory_mode_continues_after_single_target_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            material_path = root / "review_list.docx"
            good = root / "good.docx"
            bad = root / "bad.docx"
            corrupt = root / "corrupt.docx"

            document = Document()
            append_content_control(document, "review_list")
            document.save(good)
            document = Document()
            append_content_control(document, "review_list", plain_text=True)
            document.save(bad)
            corrupt.write_bytes(b"not a valid docx package")
            material = Document()
            material.add_paragraph("continue after failure", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    "--target-dir", str(root),
                    "--material-file", str(material_path),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual(1, result["modified_count"])
            self.assertEqual(2, result["failed_count"])
            self.assertEqual(
                {"bad.docx", "corrupt.docx"},
                {Path(item["target"]).name for item in result["failures"]},
            )
            self.assertIn("good.docx", stderr.getvalue())

    def test_directory_mode_accepts_markdown_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "markdown_target.docx"
            material = root / "section.md"
            document = Document()
            for style_name in ("标题_图", "标题_表", "表格文字"):
                document.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH)
            append_content_control(document, "section")
            document.save(target)
            material.write_text("Directory Markdown\n\nMarkdown body\n", encoding="utf-8")

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    "--target-dir", str(root),
                    "--material-file", str(material),
                ])

            self.assertEqual(0, exit_code)
            output = Document(target)
            text = "".join(
                node.text or ""
                for node in find_content_control_by_tag(output, "section").iter(qn("w:t"))
            )
            self.assertIn("Directory Markdown", text)
            self.assertIn("Markdown body", text)

    def test_directory_mode_reports_empty_scan_without_modifying_material(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            material = root / "review_list.docx"
            document = Document()
            document.add_paragraph("material only")
            document.save(material)

            stdout = StringIO()
            stderr = StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = main([
                    "fill",
                    "--target-dir", str(root),
                    "--material-file", str(material),
                ])

            self.assertEqual(0, exit_code)
            result = json.loads(stdout.getvalue())
            self.assertEqual(0, result["scanned_count"])
            self.assertEqual(0, result["modified_count"])
            self.assertIn("实际修改：0 个", stderr.getvalue())

    def test_fill_service_preview_and_execute_use_structured_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.docx"
            unmatched = root / "unmatched.docx"
            material = root / "review_list.docx"
            document = Document()
            append_content_control(document, "review_list")
            append_content_control(document, "review_list")
            document.save(target)
            document = Document()
            append_content_control(document, "other_tag")
            document.save(unmatched)
            source = Document()
            source.add_paragraph("service result")
            source.save(material)

            request = FillRequest(
                mode="directory",
                target_dir=root,
                materials=[material],
            )
            preview = preview_fill(request)
            self.assertEqual(2, preview.scanned_count)
            self.assertEqual(1, len(preview.matched_targets))
            self.assertEqual(1, len(preview.unmatched_targets))
            result = execute_fill(request, preview=preview)
            self.assertFalse(result.cancelled)
            self.assertEqual(1, len(result.modified_targets))
            self.assertEqual(1, len(result.unmatched_targets))
            controls = find_content_controls_by_tag(Document(target), "review_list")
            self.assertEqual(2, len(controls))
            for control in controls:
                self.assertIn(
                    "service result",
                    "".join(node.text or "" for node in control.iter(qn("w:t"))),
                )

    def test_fill_service_honors_cancellation_before_next_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.docx"
            material = root / "slot.docx"
            document = Document()
            append_content_control(document, "slot")
            document.save(target)
            source = Document()
            source.add_paragraph("cancelled")
            source.save(material)

            from threading import Event

            cancel = Event()
            cancel.set()
            result = execute_fill(
                FillRequest(mode="single", target_docs=[target], materials=[material]),
                cancel_event=cancel,
            )
            self.assertTrue(result.cancelled)
            self.assertEqual([], result.modified_targets)

    def test_directory_mode_output_dir_preserves_relative_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            output_dir = root / "outputs"
            material_path = root / "review_list.docx"
            target = nested / "target.docx"
            document = Document()
            append_content_control(document, "review_list")
            document.save(target)
            material = Document()
            material.add_paragraph("separate output", style="Normal")
            material.save(material_path)

            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    "--target-dir", str(root),
                    "--material-file", str(material_path),
                    "--output-dir", str(output_dir),
                ])

            self.assertEqual(0, exit_code)
            output_path = output_dir / "nested" / "target_填充.docx"
            self.assertTrue(output_path.is_file())
            self.assertIn(
                "separate output",
                "".join(
                    node.text or ""
                    for node in find_content_control_by_tag(Document(output_path), "review_list").iter(qn("w:t"))
                ),
            )

    def test_unified_cli_leaves_target_unchanged_when_no_material_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.docx"
            template = Document()
            append_content_control(template, "other_tag")
            template.save(target)
            material = Document()
            material.add_paragraph("must not be inserted", style="Normal")
            material.save(root / "missing_tag.docx")

            before = target.read_bytes()
            stdout = StringIO()
            with redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    "--target-doc", str(root / "target"),
                    "--material-file", str(root / "missing_tag"),
                ])

            self.assertEqual(0, exit_code)
            self.assertEqual(before, target.read_bytes())
            result = json.loads(stdout.getvalue())
            self.assertEqual([], result["jobs"])
            self.assertEqual(1, len(result["target_reports"][0]["unmatched_materials"]))

    def test_unified_cli_prints_readable_report_in_terminal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.docx"
            material = root / "slot.docx"
            template = Document()
            append_content_control(template, "slot")
            template.save(target)
            source = Document()
            source.add_paragraph("terminal report")
            source.save(material)

            stdout = StringIO()
            with patch.object(stdout, "isatty", return_value=True), redirect_stdout(stdout):
                exit_code = main([
                    "fill",
                    "--target-doc", str(target),
                    "--material-file", str(material),
                ])

            self.assertEqual(0, exit_code)
            output = stdout.getvalue()
            self.assertIn("插入成功 1 个", output)
            self.assertIn("slot ← slot.docx", output)
            self.assertNotIn('"jobs"', output)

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
