from pathlib import Path
import re
import sys
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn


def find_sdt(document, tag_value):
    for sdt in document._element.body.findall(".//w:sdt", document._element.nsmap):
        tag = sdt.find("./w:sdtPr/w:tag", sdt.nsmap)
        if tag is not None and tag.get(qn("w:val")) == tag_value:
            return sdt
    return None


def paragraph_text(paragraph_element):
    return "".join(
        node.text or "" for node in paragraph_element.findall(".//w:t", paragraph_element.nsmap)
    )


def paragraph_style(paragraph_element):
    style = paragraph_element.find("./w:pPr/w:pStyle", paragraph_element.nsmap)
    return style.get(qn("w:val")) if style is not None else ""


def paragraph_numbering(paragraph_element):
    num_pr = paragraph_element.find("./w:pPr/w:numPr", paragraph_element.nsmap)
    if num_pr is None:
        return None
    level = num_pr.find("./w:ilvl", num_pr.nsmap)
    num_id = num_pr.find("./w:numId", num_pr.nsmap)
    if level is None or num_id is None:
        return None
    return (
        int(level.get(qn("w:val"))),
        int(num_id.get(qn("w:val"))),
    )


def scoped_level_text(document, num_id, level):
    numbering = document.part.numbering_part.element
    num = next(
        (
            item
            for item in numbering.findall(qn("w:num"))
            if item.get(qn("w:numId")) == str(num_id)
        ),
        None,
    )
    if num is None:
        return None
    abstract_ref = num.find(qn("w:abstractNumId"))
    if abstract_ref is None:
        return None
    abstract_id = abstract_ref.get(qn("w:val"))
    abstract = next(
        (
            item
            for item in numbering.findall(qn("w:abstractNum"))
            if item.get(qn("w:abstractNumId")) == abstract_id
        ),
        None,
    )
    if abstract is None:
        return None
    name = abstract.find(qn("w:name"))
    marker = name.get(qn("w:val")) if name is not None else ""
    level_element = next(
        (
            item
            for item in abstract.findall(qn("w:lvl"))
            if item.get(qn("w:ilvl")) == str(level)
        ),
        None,
    )
    if level_element is None:
        return marker, None
    level_text = level_element.find(qn("w:lvlText"))
    return (
        marker,
        level_text.get(qn("w:val")) if level_text is not None else None,
    )


def main():
    docx_path = Path(sys.argv[1]).resolve()
    with ZipFile(docx_path) as archive:
        bad_member = archive.testzip()
        media_files = [
            name for name in archive.namelist() if name.startswith("word/media/")
        ]
    if bad_member:
        raise SystemExit(f"Corrupt DOCX member: {bad_member}")

    document = Document(docx_path)
    sdt = find_sdt(document, "function_design")
    if sdt is None:
        raise SystemExit("function_design SDT not found")
    content = sdt.find("./w:sdtContent", sdt.nsmap)
    blocks = list(content)

    paragraphs = [block for block in blocks if block.tag == qn("w:p")]
    heading_style_id = document.styles["Heading 3"].style_id
    caption_style_id = document.styles["标题_图"].style_id
    headings = [
        p for p in paragraphs if paragraph_style(p) == heading_style_id
    ]
    captions = [
        p for p in paragraphs if paragraph_style(p) == caption_style_id
    ]
    drawings = [p for p in paragraphs if p.findall(".//w:drawing", p.nsmap)]
    body_texts = [
        paragraph_text(p)
        for p in paragraphs
        if paragraph_style(p) not in {heading_style_id, caption_style_id}
        and not p.findall(".//w:drawing", p.nsmap)
    ]

    expected_captions = [
        "电源供给与上电启动功能流程图",
        "上位机通信与接口转换功能流程图",
        "AIS 信息接收与上报功能流程图",
        "外部导航信息接收功能流程图",
        "AIS 信息发射功能流程图",
        "AIS 发射远程控制功能流程图",
        "设备参数配置功能流程图",
        "自检、状态上报与异常恢复功能流程图",
    ]
    actual_captions = [paragraph_text(p) for p in captions]
    heading_numbering = [paragraph_numbering(p) for p in headings]
    heading_num_ids = {
        value[1] for value in heading_numbering if value is not None
    }
    scoped_definitions = (
        [
            scoped_level_text(
                document,
                next(iter(heading_num_ids)),
                level,
            )
            for level in (2, 3, 4)
        ]
        if len(heading_num_ids) == 1
        else None
    )
    images_keep_with_caption = all(
        p.find("./w:pPr/w:keepNext", p.nsmap) is not None
        for p in drawings
    )

    checks = {
        "blocks": len(blocks) == 40,
        "headings": len(headings) == 8,
        "body_paragraphs": len(body_texts) == 16,
        "drawings": len(drawings) == 8,
        "captions": actual_captions == expected_captions,
        "aivdm_present": any("AIVDM" in text for text in body_texts),
        "nmea_present": any("NMEA-0183" in text for text in body_texts),
        "power_present": any("18 V～36 V" in text for text in body_texts),
        "media_count": len(media_files) >= 9,
        "heading_text_unmaterialized": all(
            re.match(r"^\d+(?:\.\d+)*\s+", paragraph_text(p)) is None
            for p in headings
        ),
        "heading_numbering": (
            len(heading_numbering) == 8
            and all(value is not None and value[0] == 2 for value in heading_numbering)
            and len(heading_num_ids) == 1
        ),
        "scoped_numbering_definition": (
            scoped_definitions is not None
            and all(
                definition is not None
                and definition[0].startswith(
                    "word_template_inserter.scoped:4.2:3-5"
                )
                for definition in scoped_definitions
            )
            and [definition[1] for definition in scoped_definitions]
            == ["4.2.%3　", "4.2.%3.%4　", "4.2.%3.%4.%5　"]
        ),
        "images_keep_with_caption": images_keep_with_caption,
    }
    failed = [name for name, passed in checks.items() if not passed]
    print(
        f"blocks={len(blocks)}, headings={len(headings)}, "
        f"body_paragraphs={len(body_texts)}, drawings={len(drawings)}, "
        f"captions={len(captions)}, media_files={len(media_files)}"
    )
    print("heading_texts=" + " | ".join(paragraph_text(p) for p in headings))
    if failed:
        raise SystemExit("Validation failed: " + ", ".join(failed))
    print("Validation passed")


if __name__ == "__main__":
    main()
