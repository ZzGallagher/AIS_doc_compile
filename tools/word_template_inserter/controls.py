from __future__ import annotations

from docx.document import Document as DocumentObject
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .models import Block


_NON_RICH_TEXT_CONTROL_TYPES = {
    "w:checkBox",
    "w:citation",
    "w:comboBox",
    "w:date",
    "w:docPartList",
    "w:docPartObj",
    "w:dropDownList",
    "w:equation",
    "w:group",
    "w:picture",
    "w:text",
}


def find_content_controls_by_tag(
    document: DocumentObject,
    target_tag: str,
) -> list:
    """Return every content control with an exact Tag match."""
    matches = []
    for content_control in document._element.iter(qn("w:sdt")):
        properties = content_control.find(qn("w:sdtPr"))
        tag_element = (
            properties.find(qn("w:tag")) if properties is not None else None
        )
        tag = tag_element.get(qn("w:val"), "") if tag_element is not None else ""
        if tag == target_tag:
            matches.append(content_control)
    return matches


def find_content_control_by_tag(
    document: DocumentObject,
    target_tag: str,
):
    """Return the single rich-text content control with an exact Tag match."""
    matches = []
    discovered = []
    for content_control in document._element.iter(qn("w:sdt")):
        properties = content_control.find(qn("w:sdtPr"))
        tag_element = (
            properties.find(qn("w:tag")) if properties is not None else None
        )
        alias_element = (
            properties.find(qn("w:alias")) if properties is not None else None
        )
        tag = (
            tag_element.get(qn("w:val"), "") if tag_element is not None else ""
        )
        alias = (
            alias_element.get(qn("w:val"), "")
            if alias_element is not None
            else ""
        )
        if tag:
            discovered.append(f"{tag}（{alias or '无标题'}）")
        if tag == target_tag:
            matches.append(content_control)

    if len(matches) != 1:
        controls = "、".join(discovered) if discovered else "未发现带 Tag 的控件"
        raise ValueError(
            f"Tag 为 {target_tag!r} 的内容控件应当恰好有 1 个，"
            f"实际找到 {len(matches)} 个。当前控件：{controls}"
        )
    return matches[0]


def ensure_rich_text_content_control(content_control, target_tag: str) -> None:
    """Reject SDT types that cannot safely contain block-level rich content."""
    properties = content_control.find(qn("w:sdtPr"))
    if properties is None:
        raise ValueError(f"内容控件 {target_tag!r} 缺少 w:sdtPr")
    restricted_types = [
        tag
        for tag in _NON_RICH_TEXT_CONTROL_TYPES
        if properties.find(qn(tag)) is not None
    ]
    if restricted_types:
        display = "、".join(tag.removeprefix("w:") for tag in restricted_types)
        raise ValueError(
            f"Tag 为 {target_tag!r} 的内容控件不是适用的富文本区域控件："
            f"发现 {display}"
        )


def replace_content_control_contents(content_control, created: list) -> None:
    """Replace only w:sdtContent so the content control remains reusable."""
    content = content_control.find(qn("w:sdtContent"))
    if content is None:
        content = OxmlElement("w:sdtContent")
        content_control.append(content)
    for child in list(content):
        content.remove(child)
    for element in created:
        content.append(element)

    properties = content_control.find(qn("w:sdtPr"))
    if properties is not None:
        showing_placeholder = properties.find(qn("w:showingPlcHdr"))
        if showing_placeholder is not None:
            properties.remove(showing_placeholder)


def paragraph_style_id(paragraph_xml) -> str | None:
    properties = paragraph_xml.find(qn("w:pPr"))
    style = properties.find(qn("w:pStyle")) if properties is not None else None
    return style.get(qn("w:val")) if style is not None else None


def paragraph_text(paragraph_xml) -> str:
    return "".join(
        text.text or "" for text in paragraph_xml.iter(qn("w:t"))
    ).strip()


def matching_preceding_heading(
    document: DocumentObject,
    content_control,
    block: Block,
    heading_style_name: str,
) -> bool:
    expected_style_id = document.styles[heading_style_name].style_id
    previous = content_control.getprevious()
    while previous is not None:
        if previous.tag == qn("w:p"):
            return (
                paragraph_text(previous) == block["text"]
                and paragraph_style_id(previous) == expected_style_id
            )
        if previous.tag in {qn("w:tbl"), qn("w:sdt")}:
            return False
        previous = previous.getprevious()
    return False


def ensure_styles(
    document: DocumentObject,
    style_names: list[str | None],
) -> None:
    available = {style.name for style in document.styles}
    missing = [name for name in style_names if name and name not in available]
    if missing:
        raise ValueError(f"Word 模板缺少所需样式：{', '.join(missing)}")
