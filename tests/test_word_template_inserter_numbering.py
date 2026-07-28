from __future__ import annotations

import unittest

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from tools.word_template_inserter.numbering import (
    add_scoped_heading_numbering,
    find_materialized_parent_number,
    set_paragraph_numbering,
    validate_scoped_heading_numbering,
)


def make_numbering_template():
    numbering = OxmlElement("w:numbering")
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), "8")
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
        paragraph_style.set(qn("w:val"), str(level_number + 1))
        level.append(paragraph_style)
        level_text = OxmlElement("w:lvlText")
        level_text.set(
            qn("w:val"),
            ".".join(f"%{index}" for index in range(1, level_number + 1))
            + "\u3000",
        )
        level.append(level_text)
        abstract.append(level)
    numbering.append(abstract)
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), "1")
    abstract_reference = OxmlElement("w:abstractNumId")
    abstract_reference.set(qn("w:val"), "8")
    num.append(abstract_reference)
    numbering.append(num)
    return numbering


class ScopedHeadingNumberingTests(unittest.TestCase):
    def test_h3_to_h5_share_one_id_and_reuse_definition(self):
        numbering = make_numbering_template()
        style_ids = {3: "4", 4: "5", 5: "6"}

        first_num_id = add_scoped_heading_numbering(
            numbering,
            "4.2",
            style_ids,
            start_level=3,
            max_level=5,
        )
        abstract_count = len(numbering.findall(qn("w:abstractNum")))
        num_count = len(numbering.findall(qn("w:num")))

        second_num_id = add_scoped_heading_numbering(
            numbering,
            "4.2",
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
            "4.2",
            style_ids,
            start_level=3,
            max_level=5,
        )

        abstract_id = next(
            num.find(qn("w:abstractNumId")).get(qn("w:val"))
            for num in numbering.findall(qn("w:num"))
            if num.get(qn("w:numId")) == str(first_num_id)
        )
        abstract = next(
            item
            for item in numbering.findall(qn("w:abstractNum"))
            if item.get(qn("w:abstractNumId")) == abstract_id
        )
        texts = {
            int(level.get(qn("w:ilvl"))) + 1: level.find(
                qn("w:lvlText")
            ).get(qn("w:val"))
            for level in abstract.findall(qn("w:lvl"))
        }
        self.assertEqual(texts[3], "4.2.%3\u3000")
        self.assertEqual(texts[4], "4.2.%3.%4\u3000")
        self.assertEqual(texts[5], "4.2.%3.%4.%5\u3000")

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


if __name__ == "__main__":
    unittest.main()
