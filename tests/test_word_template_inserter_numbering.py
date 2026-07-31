from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

from tools.word_template_inserter.numbering import (
    add_scoped_heading_numbering,
    find_materialized_parent_number,
    find_parent_heading_number,
    find_template_heading_numbering,
    find_template_heading_numbering_for_content_control,
    set_paragraph_numbering,
    validate_scoped_heading_numbering,
)
from tools.word_template_inserter.profiles.generic import fill_generic
from tools.word_template_inserter.profiles.requirements import make_blocks


def make_numbering_template(
    *,
    style_ids: dict[int, str] | None = None,
    include_nsid: bool = True,
    include_tmpl: bool = True,
    never_restart_level3: bool = False,
    numbering_num_id: int = 1,
):
    style_ids = style_ids or {
        level: f"Style{level}"
        for level in range(1, 6)
    }
    numbering = OxmlElement("w:numbering")
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), "8")
    if include_nsid:
        nsid = OxmlElement("w:nsid")
        nsid.set(qn("w:val"), "10203040")
        abstract.append(nsid)
    if include_tmpl:
        template_id = OxmlElement("w:tmpl")
        template_id.set(qn("w:val"), "50607080")
        abstract.append(template_id)
    for level_number in range(1, 6):
        level = OxmlElement("w:lvl")
        level.set(qn("w:ilvl"), str(level_number - 1))
        start = OxmlElement("w:start")
        start.set(qn("w:val"), "1")
        level.append(start)
        number_format = OxmlElement("w:numFmt")
        number_format.set(qn("w:val"), "decimal")
        level.append(number_format)
        paragraph_style = OxmlElement("w:pStyle")
        paragraph_style.set(
            qn("w:val"),
            style_ids[level_number],
        )
        level.append(paragraph_style)
        level_text = OxmlElement("w:lvlText")
        level_text.set(
            qn("w:val"),
            ".".join(f"%{index}" for index in range(1, level_number + 1))
            + "\u3000",
        )
        level.append(level_text)
        if never_restart_level3 and level_number == 3:
            restart = OxmlElement("w:lvlRestart")
            restart.set(qn("w:val"), "0")
            level.append(restart)
        abstract.append(level)
    numbering.append(abstract)
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(numbering_num_id))
    abstract_reference = OxmlElement("w:abstractNumId")
    abstract_reference.set(qn("w:val"), "8")
    num.append(abstract_reference)
    numbering.append(num)
    return numbering


def install_heading_numbering(
    document: Document,
    *,
    never_restart_level3: bool = False,
    numbering_num_id: int = 1,
) -> None:
    style_ids = {
        level: document.styles[f"Heading {level}"].style_id
        for level in range(1, 6)
    }
    numbering = document.part.numbering_part.element
    for child in list(numbering):
        numbering.remove(child)
    template = make_numbering_template(
        style_ids=style_ids,
        never_restart_level3=never_restart_level3,
        numbering_num_id=numbering_num_id,
    )
    for child in list(template):
        numbering.append(child)

    for level in range(1, 6):
        style = document.styles[f"Heading {level}"].element
        properties = style.find(qn("w:pPr"))
        if properties is None:
            properties = OxmlElement("w:pPr")
            style.append(properties)
        existing = properties.find(qn("w:numPr"))
        if existing is not None:
            properties.remove(existing)
        num_pr = OxmlElement("w:numPr")
        ilvl = OxmlElement("w:ilvl")
        ilvl.set(qn("w:val"), str(level - 1))
        num_id = OxmlElement("w:numId")
        num_id.set(qn("w:val"), str(numbering_num_id))
        num_pr.append(ilvl)
        num_pr.append(num_id)
        properties.append(num_pr)


def append_automatic_parent_fixture(
    document: Document,
    tag_value: str,
):
    for index in range(1, 4):
        document.add_paragraph(f"Chapter {index}", style="Heading 1")
    document.add_paragraph("Technical plan", style="Heading 1")
    for index in range(1, 4):
        document.add_paragraph(f"Section 4.{index}", style="Heading 2")
    for index in range(1, 9):
        document.add_paragraph(
            f"Earlier topic {index}",
            style="Heading 3",
        )
    document.add_paragraph("Performance design", style="Heading 2")
    return append_content_control(document, tag_value)


def abstract_for_num_id(numbering, num_id: int):
    abstract_id = next(
        num.find(qn("w:abstractNumId")).get(qn("w:val"))
        for num in numbering.findall(qn("w:num"))
        if num.get(qn("w:numId")) == str(num_id)
    )
    return next(
        abstract
        for abstract in numbering.findall(qn("w:abstractNum"))
        if abstract.get(qn("w:abstractNumId")) == abstract_id
    )


def identity_values(numbering) -> list[str]:
    return [
        identity.get(qn("w:val"))
        for abstract in numbering.findall(qn("w:abstractNum"))
        for tag_name in ("w:nsid", "w:tmpl")
        if (identity := abstract.find(qn(tag_name))) is not None
    ]


def append_identity_blocker(numbering, nsid_value: str, tmpl_value: str):
    abstract = OxmlElement("w:abstractNum")
    abstract.set(
        qn("w:abstractNumId"),
        str(
            max(
                int(item.get(qn("w:abstractNumId")))
                for item in numbering.findall(qn("w:abstractNum"))
            )
            + 1
        ),
    )
    for tag_name, value in (
        ("w:nsid", nsid_value),
        ("w:tmpl", tmpl_value),
    ):
        identity = OxmlElement(tag_name)
        identity.set(qn("w:val"), value)
        abstract.append(identity)
    numbering.insert(
        len(numbering.findall(qn("w:abstractNum"))),
        abstract,
    )


def append_content_control(document: Document, tag_value: str):
    content_control = OxmlElement("w:sdt")
    properties = OxmlElement("w:sdtPr")
    tag = OxmlElement("w:tag")
    tag.set(qn("w:val"), tag_value)
    properties.append(tag)
    content = OxmlElement("w:sdtContent")
    content.append(OxmlElement("w:p"))
    content_control.append(properties)
    content_control.append(content)
    body = document._element.body
    section_properties = body.find(qn("w:sectPr"))
    if section_properties is None:
        body.append(content_control)
    else:
        body.insert(list(body).index(section_properties), content_control)
    return content_control


class DummyGeometry:
    @staticmethod
    def section_content_width_dxa(_section) -> int:
        return 9000


class ScopedHeadingNumberingTests(unittest.TestCase):
    def test_h1_markdown_reuses_template_numbering_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(document)
            document.add_paragraph("Existing chapter", style="Heading 1")
            append_content_control(document, "body_slot")
            document.add_paragraph("Following chapter", style="Heading 1")
            document.save(input_docx)
            markdown.write_text(
                "# Root topic\n\n## Child topic\n\n"
                "# Second root topic\n\nBody.\n",
                encoding="utf-8",
            )

            fill_generic(
                input_docx,
                markdown,
                output_docx,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            result = Document(output_docx)
            self.assertEqual(
                {1: 1, 2: 1, 3: 1, 4: 1, 5: 1},
                find_template_heading_numbering(result),
            )
            control = next(
                item
                for item in result._element.iter(qn("w:sdt"))
                if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                    qn("w:val")
                )
                == "body_slot"
            )
            heading_paragraphs = [
                paragraph
                for paragraph in control.iter(qn("w:p"))
                if (
                    paragraph.find(qn("w:pPr") + "/" + qn("w:pStyle"))
                    is not None
                    and paragraph.find(
                        qn("w:pPr") + "/" + qn("w:pStyle")
                    ).get(qn("w:val"))
                    in {
                        result.styles[f"Heading {level}"].style_id
                        for level in range(1, 6)
                    }
                )
            ]
            self.assertEqual(
                ["0", "1", "0"],
                [
                    paragraph.find(
                        qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:ilvl")
                    ).get(qn("w:val"))
                    for paragraph in heading_paragraphs
                ],
            )
            self.assertEqual(
                {"1"},
                {
                    paragraph.find(
                        qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:numId")
                    ).get(qn("w:val"))
                    for paragraph in heading_paragraphs
                },
            )
            scoped_abstracts = [
                abstract
                for abstract in result.part.numbering_part.element.findall(
                    qn("w:abstractNum")
                )
                if (
                    (name := abstract.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.scoped:"
                    )
                )
            ]
            self.assertFalse(scoped_abstracts)

    def test_h1_markdown_maps_to_heading_1_and_supports_child_heading(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(document)
            append_content_control(document, "body_slot")
            document.save(input_docx)
            markdown.write_text(
                "# Root topic\n\n## Child topic\n\nBody.\n",
                encoding="utf-8",
            )

            fill_generic(
                input_docx,
                markdown,
                output_docx,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            result = Document(output_docx)
            control = next(
                item
                for item in result._element.iter(qn("w:sdt"))
                if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                    qn("w:val")
                ) == "body_slot"
            )
            heading_blocks = [
                paragraph
                for paragraph in control.iter(qn("w:p"))
                if paragraph.find(qn("w:pPr") + "/" + qn("w:pStyle")) is not None
            ]
            self.assertEqual(
                ["Root topic", "Child topic"],
                [
                    "".join(node.text or "" for node in paragraph.iter(qn("w:t")))
                    for paragraph in heading_blocks[:2]
                ],
            )
            self.assertEqual(
                ["0", "1"],
                [
                    paragraph.find(qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:ilvl")).get(qn("w:val"))
                    for paragraph in heading_blocks[:2]
                ],
            )

    def test_h2_to_h5_markdown_reuses_dynamic_template_numbering(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(document, numbering_num_id=17)
            for index in range(3):
                document.add_paragraph(
                    f"Chapter {index + 1}",
                    style="Heading 1",
                )
            content_control = append_content_control(document, "body_slot")
            document.add_paragraph("Following topic", style="Heading 2")
            document.save(input_docx)
            markdown.write_text(
                "## Level 2\n\n"
                "### Level 3\n\n"
                "#### Level 4\n\n"
                "##### Level 5\n\n"
                "## Next level 2\n\nBody.\n",
                encoding="utf-8",
            )

            fill_generic(
                input_docx,
                markdown,
                output_docx,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            result = Document(output_docx)
            self.assertEqual(
                {2: 17, 3: 17, 4: 17, 5: 17},
                find_template_heading_numbering(
                    result,
                    start_level=2,
                    max_level=5,
                ),
            )
            result_control = next(
                item
                for item in result._element.iter(qn("w:sdt"))
                if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                    qn("w:val")
                )
                == "body_slot"
            )
            heading_style_ids = {
                result.styles[f"Heading {level}"].style_id
                for level in range(2, 6)
            }
            heading_paragraphs = [
                paragraph
                for paragraph in result_control.iter(qn("w:p"))
                if (
                    paragraph.find(qn("w:pPr") + "/" + qn("w:pStyle")) is not None
                    and paragraph.find(
                        qn("w:pPr") + "/" + qn("w:pStyle")
                    ).get(qn("w:val"))
                    in heading_style_ids
                )
            ]
            self.assertEqual(
                ["1", "2", "3", "4", "1"],
                [
                    paragraph.find(
                        qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:ilvl")
                    ).get(qn("w:val"))
                    for paragraph in heading_paragraphs
                ],
            )
            self.assertEqual(
                {"17"},
                {
                    paragraph.find(
                        qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:numId")
                    ).get(qn("w:val"))
                    for paragraph in heading_paragraphs
                },
            )
            scoped_abstracts = [
                abstract
                for abstract in result.part.numbering_part.element.findall(
                    qn("w:abstractNum")
                )
                if (
                    (name := abstract.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.scoped:"
                    )
                )
            ]
            self.assertFalse(scoped_abstracts)
            self.assertEqual(
                {2: 17, 3: 17, 4: 17, 5: 17},
                find_template_heading_numbering_for_content_control(
                    result,
                    result_control,
                    start_level=2,
                    max_level=5,
                ),
            )

    def test_child_heading_numbering_falls_back_for_incompatible_template(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(document, numbering_num_id=17)
            for index in range(3):
                document.add_paragraph(
                    f"Chapter {index + 1}",
                    style="Heading 1",
                )
            append_content_control(document, "body_slot")
            heading5_properties = document.styles["Heading 5"].element.find(
                qn("w:pPr")
            )
            heading5_properties.remove(heading5_properties.find(qn("w:numPr")))
            document.save(input_docx)
            markdown.write_text("## Child topic\n\nBody.\n", encoding="utf-8")

            fill_generic(
                input_docx,
                markdown,
                output_docx,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            result = Document(output_docx)
            result_control = next(
                item
                for item in result._element.iter(qn("w:sdt"))
                if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                    qn("w:val")
                )
                == "body_slot"
            )
            heading = next(
                paragraph
                for paragraph in result_control.iter(qn("w:p"))
                if paragraph.find(qn("w:pPr") + "/" + qn("w:pStyle")) is not None
            )
            self.assertNotEqual(
                "17",
                heading.find(
                    qn("w:pPr") + "/" + qn("w:numPr") + "/" + qn("w:numId")
                ).get(qn("w:val")),
            )
            scoped_abstracts = [
                abstract
                for abstract in result.part.numbering_part.element.findall(
                    qn("w:abstractNum")
                )
                if (
                    (name := abstract.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.scoped:"
                    )
                )
            ]
            self.assertTrue(scoped_abstracts)

    def test_h3_to_h5_share_one_id_and_reuse_definition(self):
        style_ids = {3: "Topic3", 4: "Topic4", 5: "Topic5"}
        numbering = make_numbering_template(
            style_ids={
                1: "Topic1",
                2: "Topic2",
                **style_ids,
            }
        )

        first_num_id = add_scoped_heading_numbering(
            numbering,
            "2.7",
            style_ids,
            start_level=3,
            max_level=5,
        )
        abstract_count = len(numbering.findall(qn("w:abstractNum")))
        num_count = len(numbering.findall(qn("w:num")))

        second_num_id = add_scoped_heading_numbering(
            numbering,
            "2.7",
            style_ids,
            start_level=3,
            max_level=5,
        )

        self.assertEqual(first_num_id, second_num_id)
        self.assertEqual(
            abstract_count,
            len(numbering.findall(qn("w:abstractNum"))),
        )
        self.assertEqual(num_count, len(numbering.findall(qn("w:num"))))
        validate_scoped_heading_numbering(
            numbering,
            first_num_id,
            "2.7",
            style_ids,
            start_level=3,
            max_level=5,
        )

        abstract = abstract_for_num_id(numbering, first_num_id)
        texts = {
            int(level.get(qn("w:ilvl"))) + 1: level.find(
                qn("w:lvlText")
            ).get(qn("w:val"))
            for level in abstract.findall(qn("w:lvl"))
        }
        self.assertEqual(texts[3], "2.7.%3\u3000")
        self.assertEqual(texts[4], "2.7.%3.%4\u3000")
        self.assertEqual(texts[5], "2.7.%3.%4.%5\u3000")
        self.assertFalse(
            any(
                level.find(qn("w:pStyle")) is not None
                for level in abstract.findall(qn("w:lvl"))
            )
        )

    def test_template_definition_is_not_modified(self):
        style_ids = {
            level: f"Outline{level}"
            for level in range(1, 6)
        }
        numbering = make_numbering_template(style_ids=style_ids)
        template = numbering.findall(qn("w:abstractNum"))[0]
        before = etree.tostring(template)

        add_scoped_heading_numbering(
            numbering,
            "8.3",
            {level: style_ids[level] for level in range(3, 6)},
            start_level=3,
            max_level=5,
        )

        self.assertEqual(before, etree.tostring(template))

    def test_missing_identity_nodes_are_created(self):
        style_ids = {
            level: f"Section{level}"
            for level in range(1, 6)
        }
        for include_nsid, include_tmpl in (
            (False, True),
            (True, False),
            (False, False),
        ):
            with self.subTest(
                include_nsid=include_nsid,
                include_tmpl=include_tmpl,
            ):
                numbering = make_numbering_template(
                    style_ids=style_ids,
                    include_nsid=include_nsid,
                    include_tmpl=include_tmpl,
                )
                num_id = add_scoped_heading_numbering(
                    numbering,
                    "5.4",
                    {
                        level: style_ids[level]
                        for level in range(3, 6)
                    },
                    start_level=3,
                    max_level=5,
                )
                abstract = abstract_for_num_id(numbering, num_id)
                for tag_name in ("w:nsid", "w:tmpl"):
                    value = abstract.find(qn(tag_name)).get(qn("w:val"))
                    self.assertRegex(value, r"^[0-9A-F]{8}$")

    def test_identity_allocation_avoids_case_insensitive_cross_collisions(self):
        style_ids = {
            level: f"Clause{level}"
            for level in range(1, 6)
        }
        probe = make_numbering_template(style_ids=style_ids)
        probe_num_id = add_scoped_heading_numbering(
            probe,
            "3.9",
            {level: style_ids[level] for level in range(3, 6)},
            start_level=3,
            max_level=5,
        )
        probe_abstract = abstract_for_num_id(probe, probe_num_id)
        blocked_nsid = probe_abstract.find(qn("w:nsid")).get(qn("w:val"))
        blocked_tmpl = probe_abstract.find(qn("w:tmpl")).get(qn("w:val"))

        numbering = make_numbering_template(style_ids=style_ids)
        append_identity_blocker(
            numbering,
            blocked_tmpl.lower(),
            blocked_nsid.lower(),
        )
        num_id = add_scoped_heading_numbering(
            numbering,
            "3.9",
            {level: style_ids[level] for level in range(3, 6)},
            start_level=3,
            max_level=5,
        )
        abstract = abstract_for_num_id(numbering, num_id)
        values = identity_values(numbering)
        normalized = [value.upper() for value in values]
        scoped_values = {
            abstract.find(qn(tag_name)).get(qn("w:val"))
            for tag_name in ("w:nsid", "w:tmpl")
        }

        self.assertEqual(len(normalized), len(set(normalized)))
        self.assertTrue(
            scoped_values.isdisjoint({blocked_nsid, blocked_tmpl})
        )

    def test_existing_legacy_scope_is_normalized_and_reused(self):
        style_ids = {
            level: f"Level{level}"
            for level in range(1, 6)
        }
        numbering = make_numbering_template(style_ids=style_ids)
        selected_styles = {
            level: style_ids[level]
            for level in range(3, 6)
        }
        num_id = add_scoped_heading_numbering(
            numbering,
            "6.2",
            selected_styles,
            start_level=3,
            max_level=5,
        )
        abstract = abstract_for_num_id(numbering, num_id)
        template = numbering.findall(qn("w:abstractNum"))[0]
        for level in abstract.findall(qn("w:lvl")):
            paragraph_style = OxmlElement("w:pStyle")
            paragraph_style.set(qn("w:val"), "LegacyStyle")
            level.insert(2, paragraph_style)
        abstract.find(qn("w:nsid")).set(
            qn("w:val"),
            template.find(qn("w:nsid")).get(qn("w:val")),
        )

        reused_num_id = add_scoped_heading_numbering(
            numbering,
            "6.2",
            selected_styles,
            start_level=3,
            max_level=5,
        )

        self.assertEqual(num_id, reused_num_id)
        self.assertFalse(
            any(
                level.find(qn("w:pStyle")) is not None
                for level in abstract.findall(qn("w:lvl"))
            )
        )
        validate_scoped_heading_numbering(
            numbering,
            num_id,
            "6.2",
            selected_styles,
            start_level=3,
            max_level=5,
        )

    def test_supported_heading_ranges_are_generic(self):
        style_ids = {
            level: f"HeadingRole{level}"
            for level in range(1, 6)
        }
        cases = (
            (2, 2, "7"),
            (3, 5, "7.4"),
            (4, 5, "7.4.2"),
            (5, 5, "7.4.2.9"),
        )
        for start_level, max_level, parent_number in cases:
            with self.subTest(
                start_level=start_level,
                max_level=max_level,
            ):
                numbering = make_numbering_template(style_ids=style_ids)
                selected_styles = {
                    level: style_ids[level]
                    for level in range(start_level, max_level + 1)
                }
                num_id = add_scoped_heading_numbering(
                    numbering,
                    parent_number,
                    selected_styles,
                    start_level=start_level,
                    max_level=max_level,
                )
                validate_scoped_heading_numbering(
                    numbering,
                    num_id,
                    parent_number,
                    selected_styles,
                    start_level=start_level,
                    max_level=max_level,
                )

    def test_missing_template_level_fails_clearly(self):
        style_ids = {
            level: f"Band{level}"
            for level in range(1, 6)
        }
        numbering = make_numbering_template(style_ids=style_ids)
        template = numbering.findall(qn("w:abstractNum"))[0]
        template.remove(
            next(
                level
                for level in template.findall(qn("w:lvl"))
                if level.get(qn("w:ilvl")) == "4"
            )
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "缺少唯一的 Heading 5",
        ):
            add_scoped_heading_numbering(
                numbering,
                "9.1",
                {level: style_ids[level] for level in range(3, 6)},
                start_level=3,
                max_level=5,
            )

    def test_parent_number_level_mismatch_fails_clearly(self):
        numbering = make_numbering_template()
        with self.assertRaisesRegex(ValueError, "层级不匹配"):
            add_scoped_heading_numbering(
                numbering,
                "2.3.4",
                {
                    3: "Style3",
                    4: "Style4",
                    5: "Style5",
                },
                start_level=3,
                max_level=5,
            )

    def test_paragraph_numbering_uses_requested_level(self):
        document = Document()
        paragraph = document.add_paragraph(style="Heading 5")
        set_paragraph_numbering(paragraph, 23, level=4)
        number_properties = paragraph._p.find(
            qn("w:pPr") + "/" + qn("w:numPr")
        )
        self.assertEqual(
            number_properties.find(qn("w:ilvl")).get(qn("w:val")),
            "4",
        )
        self.assertEqual(
            number_properties.find(qn("w:numId")).get(qn("w:val")),
            "23",
        )

    def test_materialized_heading_2_parent_is_resolved(self):
        document = Document()
        parent = document.add_paragraph(
            "4.2\u3000系统功能设计",
            style="Heading 2",
        )
        set_paragraph_numbering(parent, 0, level=1)
        content_control = OxmlElement("w:sdt")
        document._element.body.append(content_control)

        self.assertEqual(
            find_materialized_parent_number(
                document,
                content_control,
                2,
            ),
            "4.2",
        )

    def test_automatic_heading_2_parent_is_resolved(self):
        document = Document()
        install_heading_numbering(
            document,
            never_restart_level3=True,
        )
        control = append_automatic_parent_fixture(
            document,
            "body_slot",
        )

        self.assertEqual(
            find_parent_heading_number(document, control, 2),
            "4.4",
        )

    def test_non_decimal_automatic_parent_fails_clearly(self):
        document = Document()
        install_heading_numbering(document)
        control = append_automatic_parent_fixture(
            document,
            "body_slot",
        )
        numbering = document.part.numbering_part.element
        abstract = abstract_for_num_id(numbering, 1)
        level_zero = next(
            level
            for level in abstract.findall(qn("w:lvl"))
            if level.get(qn("w:ilvl")) == "0"
        )
        level_zero.find(qn("w:numFmt")).set(
            qn("w:val"),
            "upperRoman",
        )

        with self.assertRaisesRegex(RuntimeError, "十进制"):
            find_parent_heading_number(document, control, 2)

    def test_generic_profile_rejects_manual_heading_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(document)
            append_automatic_parent_fixture(document, "body_slot")
            document.save(input_docx)
            markdown.write_text(
                "### 4.4.1 Manual number\n\nBody.\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "手写章节编号"):
                fill_generic(
                    input_docx,
                    markdown,
                    output_docx,
                    target_tag="body_slot",
                    normal_style="Normal",
                    figure_caption_style="Normal",
                    table_caption_style="Normal",
                    table_style="Table Grid",
                    table_cell_style="Normal",
                )
            self.assertFalse(output_docx.exists())

    def test_generic_profile_continues_automatic_parent_numbering(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            output_docx = workdir / "output.docx"
            document = Document()
            install_heading_numbering(
                document,
                never_restart_level3=True,
            )
            append_automatic_parent_fixture(document, "body_slot")
            document.save(input_docx)
            markdown.write_text(
                "### First topic\n\nBody.\n\n"
                "#### Detail\n\nMore body.\n\n"
                "##### Deep detail\n\nDeep body.\n\n"
                "### Second topic\n\nFinal body.\n",
                encoding="utf-8",
            )

            fill_generic(
                input_docx,
                markdown,
                output_docx,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            result = Document(output_docx)
            control = next(
                item
                for item in result._element.iter(qn("w:sdt"))
                if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                    qn("w:val")
                )
                == "body_slot"
            )
            heading_paragraphs = [
                paragraph
                for paragraph in control.iter(qn("w:p"))
                if paragraph.find(
                    qn("w:pPr") + "/" + qn("w:pStyle")
                )
                is not None
                and paragraph.find(
                    qn("w:pPr") + "/" + qn("w:pStyle")
                ).get(qn("w:val"))
                in {
                    result.styles["Heading 3"].style_id,
                    result.styles["Heading 4"].style_id,
                    result.styles["Heading 5"].style_id,
                }
            ]
            self.assertEqual(4, len(heading_paragraphs))
            self.assertEqual(
                [
                    "First topic",
                    "Detail",
                    "Deep detail",
                    "Second topic",
                ],
                [
                    "".join(
                        node.text or ""
                        for node in paragraph.iter(qn("w:t"))
                    )
                    for paragraph in heading_paragraphs
                ],
            )
            number_properties = [
                paragraph.find(
                    qn("w:pPr") + "/" + qn("w:numPr")
                )
                for paragraph in heading_paragraphs
            ]
            self.assertTrue(all(item is not None for item in number_properties))
            num_ids = {
                item.find(qn("w:numId")).get(qn("w:val"))
                for item in number_properties
            }
            self.assertEqual(1, len(num_ids))
            self.assertNotIn("0", num_ids)
            self.assertEqual(
                ["2", "3", "4", "2"],
                [
                    item.find(qn("w:ilvl")).get(qn("w:val"))
                    for item in number_properties
                ],
            )
            self.assertEqual({"1"}, num_ids)
            self.assertEqual(
                {3: 1, 4: 1, 5: 1},
                find_template_heading_numbering(
                    result,
                    start_level=3,
                    max_level=5,
                ),
            )
            scoped_abstracts = [
                abstract
                for abstract in result.part.numbering_part.element.findall(
                    qn("w:abstractNum")
                )
                if (
                    (name := abstract.find(qn("w:name"))) is not None
                    and (name.get(qn("w:val")) or "").startswith(
                        "word_template_inserter.scoped:"
                    )
                )
            ]
            self.assertFalse(scoped_abstracts)

    def test_generic_profile_reuses_template_numbering_on_repeat_fill(self):
        with tempfile.TemporaryDirectory() as directory:
            workdir = Path(directory)
            input_docx = workdir / "input.docx"
            markdown = workdir / "content.md"
            first_output = workdir / "first.docx"
            second_output = workdir / "second.docx"
            document = Document()
            install_heading_numbering(
                document,
                never_restart_level3=True,
            )
            append_automatic_parent_fixture(document, "body_slot")
            document.save(input_docx)
            markdown.write_text(
                "### New H3\n\nText.\n\n#### New H4\n",
                encoding="utf-8",
            )

            fill_generic(
                input_docx,
                markdown,
                first_output,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )
            fill_generic(
                first_output,
                markdown,
                second_output,
                target_tag="body_slot",
                normal_style="Normal",
                figure_caption_style="Normal",
                table_caption_style="Normal",
                table_style="Table Grid",
                table_cell_style="Normal",
            )

            observed = []
            for output in (first_output, second_output):
                result = Document(output)
                self.assertEqual(
                    {3: 1, 4: 1, 5: 1},
                    find_template_heading_numbering(
                        result,
                        start_level=3,
                        max_level=5,
                    ),
                )
                scoped_abstracts = [
                    abstract
                    for abstract in result.part.numbering_part.element.findall(
                        qn("w:abstractNum")
                    )
                    if (
                        (name := abstract.find(qn("w:name"))) is not None
                        and (name.get(qn("w:val")) or "").startswith(
                            "word_template_inserter.scoped:"
                        )
                    )
                ]
                self.assertFalse(scoped_abstracts)
                control = next(
                    item
                    for item in result._element.iter(qn("w:sdt"))
                    if item.find(qn("w:sdtPr") + "/" + qn("w:tag")).get(
                        qn("w:val")
                    )
                    == "body_slot"
                )
                observed.append(
                    (
                        find_template_heading_numbering(
                            result,
                            start_level=3,
                            max_level=5,
                        ),
                        {
                            paragraph.find(
                                qn("w:pPr")
                                + "/"
                                + qn("w:numPr")
                                + "/"
                                + qn("w:numId")
                            ).get(qn("w:val"))
                            for paragraph in control.iter(qn("w:p"))
                            if paragraph.find(
                                qn("w:pPr") + "/" + qn("w:pStyle")
                            ) is not None
                            and paragraph.find(
                                qn("w:pPr") + "/" + qn("w:pStyle")
                            ).get(qn("w:val"))
                            in {
                                result.styles["Heading 3"].style_id,
                                result.styles["Heading 4"].style_id,
                            }
                        },
                    )
                )
            self.assertEqual(observed[0], observed[1])

    def test_requirements_profile_uses_shared_scoped_numbering(self):
        document = Document()
        style_ids = {
            level: document.styles[f"Heading {level}"].style_id
            for level in range(1, 6)
        }
        numbering = document.part.numbering_part.element
        for child in list(numbering):
            numbering.remove(child)
        template_numbering = make_numbering_template(style_ids=style_ids)
        for child in list(template_numbering):
            numbering.append(child)
        blocks = [
            {
                "type": "heading",
                "level": 3,
                "text": "Requirement topic",
                "source_number": "2.8.1",
            }
        ]

        created = make_blocks(document, blocks, DummyGeometry())

        paragraph = created[0]
        number_properties = paragraph.find(
            qn("w:pPr") + "/" + qn("w:numPr")
        )
        self.assertIsNotNone(number_properties)
        num_id = int(
            number_properties.find(qn("w:numId")).get(qn("w:val"))
        )
        validate_scoped_heading_numbering(
            numbering,
            num_id,
            "2.8",
            {3: style_ids[3]},
            start_level=3,
            max_level=3,
            separator="",
        )


if __name__ == "__main__":
    unittest.main()
