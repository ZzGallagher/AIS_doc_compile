from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from lxml import etree

from .controls import (
    ensure_rich_text_content_control,
    find_content_controls_by_tag,
    find_content_control_by_tag,
    paragraph_text,
    replace_content_control_contents,
)
from .models import FillSummary
from .package_io import (
    drop_replaced_image_relationships,
    embedded_image_relationship_ids,
    save_targeted_package,
)


_UNSUPPORTED_FRAGMENT_TAGS = {
    "a:blip",
    "m:oMath",
    "m:oMathPara",
    "w:altChunk",
    "w:commentRangeEnd",
    "w:commentRangeStart",
    "w:commentReference",
    "w:customXml",
    "w:drawing",
    "w:del",
    "w:endnoteReference",
    "w:fldChar",
    "w:fldSimple",
    "w:footnoteReference",
    "w:hyperlink",
    "w:instrText",
    "w:ins",
    "w:moveFrom",
    "w:moveTo",
    "w:object",
    "w:pict",
    "w:sdt",
    "w:sectPr",
}

_IMPORTED_NUMBERING_PREFIX = "word_template_inserter.material:"

_STYLE_REFERENCE_TAGS = ("w:pStyle", "w:rStyle", "w:tblStyle")
_NUMBERING_STYLE_REFERENCE_TAGS = ("w:pStyle", "w:styleLink", "w:numStyleLink")

_VISIBLE_PARAGRAPH_TAGS = {
    "w:br",
    "w:cr",
    "w:drawing",
    "w:fldChar",
    "w:noBreakHyphen",
    "w:object",
    "w:pict",
    "w:sym",
    "w:tab",
}


def _paragraph_has_visible_content(paragraph_xml) -> bool:
    if paragraph_text(paragraph_xml):
        return True
    return any(
        paragraph_xml.find(".//" + qn(tag)) is not None
        for tag in _VISIBLE_PARAGRAPH_TAGS
    )


def _unsupported_features(elements: list) -> list[str]:
    found = []
    for tag in sorted(_UNSUPPORTED_FRAGMENT_TAGS):
        if any(element.find(".//" + qn(tag)) is not None for element in elements):
            found.append(tag)
    relationship_attributes = {
        qn("r:embed"),
        qn("r:id"),
        qn("r:link"),
    }
    if any(
        attribute in node.attrib
        for element in elements
        for node in element.iter()
        for attribute in relationship_attributes
    ):
        found.append("relationship")
    return found


def _remove_bookmarks(elements: list) -> None:
    """Drop navigation-only bookmark markers from a copied fragment."""
    for element in elements:
        for tag in ("w:bookmarkStart", "w:bookmarkEnd"):
            for bookmark in list(element.iter(qn(tag))):
                parent = bookmark.getparent()
                if parent is not None:
                    parent.remove(bookmark)


def _styles_by_id(document) -> dict[str, object]:
    return {style.style_id: style for style in document.styles}


def _styles_by_name(document) -> dict[str, object]:
    styles = {}
    for style in document.styles:
        if style.name in styles:
            raise ValueError(f"Word 文档存在重复样式名称：{style.name!r}")
        styles[style.name] = style
    return styles


def _resolve_style_id(
    source_document,
    target_document,
    source_style_id: str,
    *,
    style_kind: str = "样式",
) -> str:
    source_style = _styles_by_id(source_document).get(source_style_id)
    if source_style is None:
        raise ValueError(
            f"Word 材料引用了不存在的源{style_kind} ID：{source_style_id!r}"
        )
    target_style = _styles_by_name(target_document).get(source_style.name)
    if target_style is None:
        raise ValueError(
            f"目标 Word 模板缺少材料引用的{style_kind}：{source_style.name!r}"
        )
    if source_style.type != target_style.type:
        raise ValueError(
            f"源{style_kind}与目标同名{style_kind}类型不一致："
            f"{source_style.name!r}"
        )
    return target_style.style_id


def _materialize_implicit_paragraph_styles(source_document, elements: list) -> None:
    """Make inherited source paragraph styles explicit before copying OOXML."""
    for element in elements:
        for paragraph_xml in element.iter(qn("w:p")):
            properties = paragraph_xml.find(qn("w:pPr"))
            style = (
                properties.find(qn("w:pStyle"))
                if properties is not None
                else None
            )
            if style is not None:
                continue
            paragraph = Paragraph(paragraph_xml, source_document._body)
            paragraph_style = paragraph.style
            if (
                paragraph_style is None
                or paragraph_style.type != WD_STYLE_TYPE.PARAGRAPH
            ):
                continue
            if properties is None:
                properties = OxmlElement("w:pPr")
                paragraph_xml.insert(0, properties)
            style = OxmlElement("w:pStyle")
            style.set(qn("w:val"), paragraph_style.style_id)
            properties.insert(0, style)


def _remap_style_references(
    source_document,
    target_document,
    elements: list,
) -> None:
    for element in elements:
        for tag in _STYLE_REFERENCE_TAGS:
            for style in element.iter(qn(tag)):
                source_style_id = style.get(qn("w:val"))
                if not source_style_id:
                    continue
                style.set(
                    qn("w:val"),
                    _resolve_style_id(
                        source_document,
                        target_document,
                        source_style_id,
                        style_kind="样式",
                    ),
                )


def _remap_numbering_style_references(
    source_document,
    target_document,
    element,
) -> None:
    for tag in _NUMBERING_STYLE_REFERENCE_TAGS:
        for style in element.iter(qn(tag)):
            source_style_id = style.get(qn("w:val"))
            if not source_style_id:
                continue
            style.set(
                qn("w:val"),
                _resolve_style_id(
                    source_document,
                    target_document,
                    source_style_id,
                    style_kind="编号样式",
                ),
            )


def _next_numbering_id(elements: list, attribute: str) -> int:
    values = []
    for element in elements:
        value = element.get(qn(attribute))
        if value is None:
            continue
        try:
            values.append(int(value))
        except ValueError as exc:
            raise ValueError(f"编号 ID 不是十进制整数：{value!r}") from exc
    return max(values, default=0) + 1


def _numbering_identity_values(numbering) -> set[str]:
    values = set()
    for abstract in numbering.findall(qn("w:abstractNum")):
        for tag in ("w:nsid", "w:tmpl"):
            item = abstract.find(qn(tag))
            value = item.get(qn("w:val")) if item is not None else None
            if value:
                values.add(value.upper())
    return values


def _allocate_numbering_identity(
    marker: str,
    role: str,
    reserved: set[str],
) -> str:
    attempt = 0
    while True:
        value = hashlib.sha256(
            f"{marker}:{role}:{attempt}".encode("utf-8")
        ).hexdigest()[:8].upper()
        if value not in reserved:
            reserved.add(value)
            return value
        attempt += 1


def _set_abstract_property(abstract, tag: str, value: str) -> None:
    item = abstract.find(qn(tag))
    if item is None:
        item = OxmlElement(tag)
        if tag == "w:nsid":
            insert_at = 0
        else:
            following = {
                "w:tmpl": {
                    qn("w:name"),
                    qn("w:styleLink"),
                    qn("w:numStyleLink"),
                    qn("w:lvl"),
                },
                "w:name": {
                    qn("w:styleLink"),
                    qn("w:numStyleLink"),
                    qn("w:lvl"),
                },
            }[tag]
            insert_at = next(
                (
                    index
                    for index, child in enumerate(abstract)
                    if child.tag in following
                ),
                len(abstract),
            )
        abstract.insert(insert_at, item)
    item.set(qn("w:val"), value)


def _abstract_marker(source_abstract) -> str:
    normalized = deepcopy(source_abstract)
    normalized.attrib.pop(qn("w:abstractNumId"), None)
    for tag in ("w:nsid", "w:tmpl", "w:name"):
        item = normalized.find(qn(tag))
        if item is not None:
            normalized.remove(item)
    digest = hashlib.sha256(_canonical_xml(normalized)).hexdigest()[:20]
    return f"{_IMPORTED_NUMBERING_PREFIX}{digest}"


def _find_numbering_instance(numbering, num_id: str):
    matches = [
        item
        for item in numbering.findall(qn("w:num"))
        if item.get(qn("w:numId")) == num_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Word 材料编号实例 numId={num_id} 应当恰好有 1 个，"
            f"实际找到 {len(matches)} 个"
        )
    return matches[0]


def _find_abstract_numbering(numbering, abstract_id: str):
    matches = [
        item
        for item in numbering.findall(qn("w:abstractNum"))
        if item.get(qn("w:abstractNumId")) == abstract_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Word 材料编号定义 abstractNumId={abstract_id} "
            f"应当恰好有 1 个，实际找到 {len(matches)} 个"
        )
    return matches[0]


def _insert_abstract_before_number_instances(numbering, abstract) -> None:
    first_num = next(
        (
            index
            for index, child in enumerate(numbering)
            if child.tag == qn("w:num")
        ),
        len(numbering),
    )
    numbering.insert(first_num, abstract)


def _ensure_numbering_is_self_contained(abstract, num) -> None:
    if (
        abstract.find(".//" + qn("w:lvlPicBulletId")) is not None
        or num.find(".//" + qn("w:lvlPicBulletId")) is not None
    ):
        raise ValueError("Word 材料中的图片项目符号暂不支持迁移")


def migrate_numbering(
    source_document,
    target_document,
    elements: list,
) -> dict[int, int]:
    """Copy referenced numbering definitions and remap fragment numIds."""
    references: dict[int, list] = {}
    for element in elements:
        for num_pr in element.iter(qn("w:numPr")):
            num_id = num_pr.find(qn("w:numId"))
            if num_id is None or num_id.get(qn("w:val")) is None:
                raise ValueError("Word 材料存在缺少 numId 的段落编号")
            source_id = int(num_id.get(qn("w:val")))
            if source_id != 0:
                references.setdefault(source_id, []).append(num_id)
    if not references:
        return {}

    source_numbering = source_document.part.numbering_part.element
    target_numbering = target_document.part.numbering_part.element
    reserved_identities = _numbering_identity_values(target_numbering)
    abstract_mapping: dict[str, int] = {}
    num_mapping: dict[int, int] = {}

    for source_num_id in sorted(references):
        source_num = _find_numbering_instance(
            source_numbering,
            str(source_num_id),
        )
        abstract_ref = source_num.find(qn("w:abstractNumId"))
        if abstract_ref is None or abstract_ref.get(qn("w:val")) is None:
            raise ValueError(
                f"Word 材料编号实例 numId={source_num_id} 缺少 abstractNumId"
            )
        source_abstract_id = abstract_ref.get(qn("w:val"))
        source_abstract = _find_abstract_numbering(
            source_numbering,
            source_abstract_id,
        )
        _ensure_numbering_is_self_contained(source_abstract, source_num)
        marker = _abstract_marker(source_abstract)
        target_abstract_id = abstract_mapping.get(source_abstract_id)
        if target_abstract_id is None:
            existing = [
                abstract
                for abstract in target_numbering.findall(qn("w:abstractNum"))
                if (
                    (name := abstract.find(qn("w:name"))) is not None
                    and name.get(qn("w:val")) == marker
                )
            ]
            if len(existing) > 1:
                raise RuntimeError(f"导入编号定义标记重复：{marker}")
            if existing:
                target_abstract_id = int(
                    existing[0].get(qn("w:abstractNumId"))
                )
            else:
                target_abstract = deepcopy(source_abstract)
                _remap_numbering_style_references(
                    source_document,
                    target_document,
                    target_abstract,
                )
                target_abstract_id = _next_numbering_id(
                    target_numbering.findall(qn("w:abstractNum")),
                    "w:abstractNumId",
                )
                target_abstract.set(
                    qn("w:abstractNumId"),
                    str(target_abstract_id),
                )
                _set_abstract_property(target_abstract, "w:name", marker)
                _set_abstract_property(
                    target_abstract,
                    "w:nsid",
                    _allocate_numbering_identity(
                        marker,
                        "nsid",
                        reserved_identities,
                    ),
                )
                _set_abstract_property(
                    target_abstract,
                    "w:tmpl",
                    _allocate_numbering_identity(
                        marker,
                        "tmpl",
                        reserved_identities,
                    ),
                )
                _insert_abstract_before_number_instances(
                    target_numbering,
                    target_abstract,
                )
            abstract_mapping[source_abstract_id] = target_abstract_id

        target_num_id = _next_numbering_id(
            target_numbering.findall(qn("w:num")),
            "w:numId",
        )
        target_num = deepcopy(source_num)
        target_num.set(qn("w:numId"), str(target_num_id))
        target_num.find(qn("w:abstractNumId")).set(
            qn("w:val"),
            str(target_abstract_id),
        )
        target_numbering.append(target_num)
        num_mapping[source_num_id] = target_num_id
        for num_id_node in references[source_num_id]:
            num_id_node.set(qn("w:val"), str(target_num_id))
    return num_mapping


def drop_unused_imported_numbering(document) -> int:
    used_num_ids = {
        item.get(qn("w:val"))
        for item in document._element.iter(qn("w:numId"))
        if item.get(qn("w:val")) is not None
    }
    numbering = document.part.numbering_part.element
    imported_abstract_ids = {
        abstract.get(qn("w:abstractNumId"))
        for abstract in numbering.findall(qn("w:abstractNum"))
        if (
            (name := abstract.find(qn("w:name"))) is not None
            and (name.get(qn("w:val")) or "").startswith(
                _IMPORTED_NUMBERING_PREFIX
            )
        )
    }
    removed = 0
    for num in list(numbering.findall(qn("w:num"))):
        num_id = num.get(qn("w:numId"))
        abstract_ref = num.find(qn("w:abstractNumId"))
        abstract_id = (
            abstract_ref.get(qn("w:val"))
            if abstract_ref is not None
            else None
        )
        if abstract_id in imported_abstract_ids and num_id not in used_num_ids:
            numbering.remove(num)
            removed += 1

    referenced_abstract_ids = {
        ref.get(qn("w:val"))
        for num in numbering.findall(qn("w:num"))
        if (ref := num.find(qn("w:abstractNumId"))) is not None
    }
    for abstract in list(numbering.findall(qn("w:abstractNum"))):
        abstract_id = abstract.get(qn("w:abstractNumId"))
        if (
            abstract_id in imported_abstract_ids
            and abstract_id not in referenced_abstract_ids
        ):
            numbering.remove(abstract)
    return removed


def _text_style(document, paragraph_xml):
    paragraph = Paragraph(paragraph_xml, document._body)
    style = paragraph.style
    if style is None or style.type != WD_STYLE_TYPE.PARAGRAPH:
        raise ValueError("Word 纯文字材料存在无法识别的正文段落样式")
    return style


def _style_outline_level(style) -> int | None:
    current = style
    visited = set()
    while current is not None and current.style_id not in visited:
        visited.add(current.style_id)
        properties = current._element.find(qn("w:pPr"))
        outline = (
            properties.find(qn("w:outlineLvl"))
            if properties is not None
            else None
        )
        if outline is not None:
            value = outline.get(qn("w:val"))
            return int(value) if value is not None else None
        current = current.base_style
    return None


def parse_word_material(
    material_path: Path,
    target_document,
) -> tuple[object, list, str]:
    """Return self-contained Word body blocks and their strict material kind."""
    source = Document(material_path)
    paragraphs = []
    tables = []
    unexpected = []
    for child in source._element.body.iterchildren():
        if child.tag == qn("w:sectPr"):
            continue
        if child.tag == qn("w:p"):
            paragraphs.append(child)
        elif child.tag == qn("w:tbl"):
            tables.append(child)
        else:
            unexpected.append(etree.QName(child).localname)
    if unexpected:
        raise ValueError(
            "Word 材料正文包含不支持的顶层内容："
            + "、".join(sorted(set(unexpected)))
        )

    visible_paragraphs = [
        paragraph
        for paragraph in paragraphs
        if _paragraph_has_visible_content(paragraph)
    ]
    if tables and visible_paragraphs:
        raise ValueError(
            "Word 材料必须是纯文字或纯表格，不能同时包含正文段落和表格"
        )
    if tables:
        elements = tables
        material_kind = "table"
    elif visible_paragraphs:
        elements = paragraphs
        material_kind = "text"
    else:
        raise ValueError("Word 材料中没有可填充的纯文字或纯表格内容")

    unsupported = _unsupported_features(elements)
    if unsupported:
        raise ValueError(
            "Word 材料只允许自包含的文字或表格，发现不支持的对象："
            + "、".join(unsupported)
        )

    if material_kind == "text":
        styles = {
            _text_style(source, paragraph).style_id
            for paragraph in paragraphs
        }
        if len(styles) != 1:
            raise ValueError(
                "Word 纯文字材料有且只能使用一种正文段落样式，"
                f"实际发现 {len(styles)} 种：{sorted(styles)}"
            )
        style = _text_style(source, paragraphs[0])
        outline_level = _style_outline_level(style)
        if outline_level is not None and outline_level < 9:
            raise ValueError(
                "Word 纯文字材料只能使用正文样式，不能使用标题或大纲样式："
                f"{style.name}"
            )

    _materialize_implicit_paragraph_styles(source, elements)
    created = [deepcopy(element) for element in elements]
    _remap_style_references(source, target_document, created)
    _remove_bookmarks(created)
    return source, created, material_kind


def _canonical_xml(element) -> bytes:
    return etree.tostring(
        element,
        method="c14n",
        exclusive=True,
        with_comments=True,
    )


def audit_word_output(
    output_path: Path,
    target_tag: str,
    expected_elements: list,
    material_kind: str,
) -> None:
    document = Document(output_path)
    control = find_content_control_by_tag(document, target_tag)
    ensure_rich_text_content_control(control, target_tag)
    content = control.find(qn("w:sdtContent"))
    if content is None:
        raise RuntimeError(f"内容控件 {target_tag!r} 缺少 w:sdtContent")
    actual = [
        child
        for child in content
        if child.tag in {qn("w:p"), qn("w:tbl")}
    ]
    if len(actual) != len(expected_elements):
        raise RuntimeError(
            f"Word 材料块数量校验失败：期望 {len(expected_elements)}，"
            f"实际 {len(actual)}"
        )
    expected_tag = qn("w:p") if material_kind == "text" else qn("w:tbl")
    if any(element.tag != expected_tag for element in actual):
        raise RuntimeError(f"Word {material_kind} 材料的块类型发生变化")
    if [
        _canonical_xml(element) for element in actual
    ] != [
        _canonical_xml(element) for element in expected_elements
    ]:
        raise RuntimeError("Word 材料未按原 OOXML 内容直接填入目标控件")
    numbering = document.part.numbering_part.element
    for num_id in {
        int(item.get(qn("w:val")))
        for element in actual
        for item in element.iter(qn("w:numId"))
        if item.get(qn("w:val")) not in {None, "0"}
    }:
        _find_numbering_instance(numbering, str(num_id))
    if any(
        element.find(".//" + qn(tag)) is not None
        for element in actual
        for tag in ("w:bookmarkStart", "w:bookmarkEnd")
    ):
        raise RuntimeError("Word 材料复制后仍残留书签标记")


def audit_word_output_multiple(
    output_path: Path,
    target_tag: str,
    expected_elements: list,
    material_kind: str,
    expected_control_count: int,
) -> None:
    """Audit copied Word material in every matching content control."""
    document = Document(output_path)
    controls = find_content_controls_by_tag(document, target_tag)
    if len(controls) != expected_control_count:
        raise RuntimeError(
            f"Tag {target_tag!r} output count mismatch: expected "
            f"{expected_control_count}, actual {len(controls)}"
        )
    expected_tag = qn("w:p") if material_kind == "text" else qn("w:tbl")
    for control in controls:
        ensure_rich_text_content_control(control, target_tag)
        content = control.find(qn("w:sdtContent"))
        if content is None:
            raise RuntimeError(f"Content control {target_tag!r} lacks w:sdtContent")
        actual = [
            child for child in content
            if child.tag in {qn("w:p"), qn("w:tbl")}
        ]
        if len(actual) != len(expected_elements):
            raise RuntimeError("Word material block count mismatch")
        if any(element.tag != expected_tag for element in actual):
            raise RuntimeError("Word material block type changed")
        if [
            _canonical_xml(element) for element in actual
        ] != [
            _canonical_xml(element) for element in expected_elements
        ]:
            raise RuntimeError("Word material was not copied directly")
        if any(
            element.find(".//" + qn(tag)) is not None
            for element in actual
            for tag in ("w:bookmarkStart", "w:bookmarkEnd")
        ):
            raise RuntimeError("Word material still contains bookmarks")
    numbering = document.part.numbering_part.element
    for num_id in {
        int(item.get(qn("w:val")))
        for control in controls
        for item in control.iter(qn("w:numId"))
        if item.get(qn("w:val")) not in {None, "0"}
    }:
        _find_numbering_instance(numbering, str(num_id))


def fill_word(
    input_docx: Path,
    material_docx: Path,
    output_docx: Path,
    *,
    target_tag: str,
    all_matches: bool = False,
) -> FillSummary:
    document = Document(input_docx)
    content_controls = (
        find_content_controls_by_tag(document, target_tag)
        if all_matches
        else [find_content_control_by_tag(document, target_tag)]
    )
    if not content_controls:
        raise ValueError(f"Tag {target_tag!r} was not found")
    for content_control in content_controls:
        ensure_rich_text_content_control(content_control, target_tag)
    source_document, created, material_kind = parse_word_material(
        material_docx,
        document,
    )
    numbering_mapping = migrate_numbering(
        source_document,
        document,
        created,
    )
    old_image_relationship_ids = set()
    for content_control in content_controls:
        old_image_relationship_ids.update(
            embedded_image_relationship_ids(content_control)
        )
        replace_content_control_contents(
            content_control,
            [deepcopy(element) for element in created],
        )
    drop_unused_imported_numbering(document)
    removed_image_parts = drop_replaced_image_relationships(
        document,
        old_image_relationship_ids,
    )
    relationships_changed = any(
        relationship_id not in document.part.rels
        for relationship_id in old_image_relationship_ids
    )

    output_docx.parent.mkdir(parents=True, exist_ok=True)
    save_targeted_package(
        document,
        input_docx,
        output_docx,
        removed_image_parts=removed_image_parts,
        include_images=False,
        include_relationships=relationships_changed,
        include_numbering=bool(numbering_mapping),
    )
    if all_matches:
        audit_word_output_multiple(
            output_docx,
            target_tag,
            created,
            material_kind,
            expected_control_count=len(content_controls),
        )
    else:
        audit_word_output(output_docx, target_tag, created, material_kind)
    return FillSummary(
        profile="word",
        material_type="word",
        material_kind=material_kind,
        target_tag=target_tag,
        output=output_docx,
        blocks=len(created),
        tables=len(created) if material_kind == "table" else 0,
        numbering_instances=len(numbering_mapping),
    )
