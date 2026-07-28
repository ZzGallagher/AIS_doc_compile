from __future__ import annotations

import re
from copy import deepcopy

from docx.document import Document as DocumentObject
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .controls import paragraph_style_id, paragraph_text


MATERIALIZED_NUMBER_RE = re.compile(
    r"^(?P<number>\d+(?:\.\d+)*)(?:\u3000|\s)+"
)
SCOPED_NUMBERING_NAME_PREFIX = "word_template_inserter.scoped"


def _next_id(elements, attr_name: str) -> int:
    values = [
        int(element.get(qn(attr_name)))
        for element in elements
        if element.get(qn(attr_name)) is not None
    ]
    return max(values, default=0) + 1


def _numbering_marker(
    parent_number: str,
    start_level: int,
    max_level: int,
    separator: str,
) -> str:
    separator_code = separator.encode("unicode_escape").decode("ascii")
    return (
        f"{SCOPED_NUMBERING_NAME_PREFIX}:"
        f"{parent_number}:{start_level}-{max_level}:{separator_code}"
    )


def _level_text(
    parent_number: str,
    start_level: int,
    current_level: int,
    separator: str,
) -> str:
    counters = ".".join(
        f"%{level}" for level in range(start_level, current_level + 1)
    )
    return f"{parent_number}.{counters}{separator}"


def _abstract_for_num_id(numbering, num_id: int):
    matching_nums = [
        num
        for num in numbering.findall(qn("w:num"))
        if num.get(qn("w:numId")) == str(num_id)
    ]
    if len(matching_nums) != 1:
        raise RuntimeError(
            f"编号实例 numId={num_id} 应当恰好有 1 个，"
            f"实际找到 {len(matching_nums)} 个"
        )
    abstract_ref = matching_nums[0].find(qn("w:abstractNumId"))
    if abstract_ref is None:
        raise RuntimeError(f"编号实例 numId={num_id} 缺少 abstractNumId")
    abstract_id = abstract_ref.get(qn("w:val"))
    matching_abstracts = [
        abstract
        for abstract in numbering.findall(qn("w:abstractNum"))
        if abstract.get(qn("w:abstractNumId")) == abstract_id
    ]
    if len(matching_abstracts) != 1:
        raise RuntimeError(
            f"abstractNumId={abstract_id} 应当恰好有 1 个定义，"
            f"实际找到 {len(matching_abstracts)} 个"
        )
    return matching_abstracts[0]


def _validate_scoped_abstract(
    abstract,
    parent_number: str,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str,
) -> None:
    for level_number in range(start_level, max_level + 1):
        level_index = level_number - 1
        matching_levels = [
            level
            for level in abstract.findall(qn("w:lvl"))
            if level.get(qn("w:ilvl")) == str(level_index)
        ]
        if len(matching_levels) != 1:
            raise RuntimeError(
                f"作用域编号缺少唯一的 Heading {level_number} 层级定义"
            )
        level = matching_levels[0]
        paragraph_style = level.find(qn("w:pStyle"))
        expected_style_id = heading_style_ids[level_number]
        if (
            paragraph_style is None
            or paragraph_style.get(qn("w:val")) != expected_style_id
        ):
            raise RuntimeError(
                f"作用域编号的 Heading {level_number} 样式关联不正确"
            )
        level_text = level.find(qn("w:lvlText"))
        expected_text = _level_text(
            parent_number,
            start_level,
            level_number,
            separator,
        )
        if (
            level_text is None
            or level_text.get(qn("w:val")) != expected_text
        ):
            raise RuntimeError(
                f"作用域编号的 Heading {level_number} 格式不正确："
                f"期望 {expected_text!r}"
            )


def find_materialized_parent_number(
    document: DocumentObject,
    content_control,
    parent_level: int,
) -> str | None:
    """Resolve a visible parent number whose automatic numbering is suppressed."""
    if not 1 <= parent_level <= 4:
        raise ValueError(f"父标题级别必须在 1 到 4 之间，实际为 {parent_level}")

    expected_style_id = document.styles[
        f"Heading {parent_level}"
    ].style_id
    previous = content_control.getprevious()
    while previous is not None and previous.tag != qn("w:p"):
        if previous.tag in {qn("w:tbl"), qn("w:sdt")}:
            return None
        previous = previous.getprevious()
    if previous is None or paragraph_style_id(previous) != expected_style_id:
        return None

    properties = previous.find(qn("w:pPr"))
    number_id = (
        properties.find(qn("w:numPr") + "/" + qn("w:numId"))
        if properties is not None
        else None
    )
    if number_id is None or number_id.get(qn("w:val")) != "0":
        return None

    visible_text = paragraph_text(previous)
    match = MATERIALIZED_NUMBER_RE.match(visible_text)
    if match is None:
        raise RuntimeError(
            f"Heading {parent_level} 已禁用自动编号，但可见文字中"
            f"没有可解析的父编号：{visible_text!r}"
        )
    parent_number = match.group("number")
    if len(parent_number.split(".")) != parent_level:
        raise RuntimeError(
            f"Heading {parent_level} 的可见编号层级不匹配："
            f"{parent_number!r}"
        )
    return parent_number


def add_scoped_heading_numbering(
    numbering,
    parent_number: str,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str = "\u3000",
) -> int:
    """Create or reuse a real H2-H5 numbering instance under a visible parent."""
    if not 2 <= start_level <= 5:
        raise ValueError(f"起始标题级别必须在 2 到 5 之间：{start_level}")
    if not start_level <= max_level <= 5:
        raise ValueError(
            f"最大标题级别必须在 {start_level} 到 5 之间：{max_level}"
        )
    if not re.fullmatch(r"\d+(?:\.\d+)*", parent_number):
        raise ValueError(f"父编号格式无效：{parent_number!r}")
    if len(parent_number.split(".")) != start_level - 1:
        raise ValueError(
            f"父编号 {parent_number!r} 与 Heading {start_level} "
            "的层级不匹配"
        )
    missing_styles = [
        level
        for level in range(start_level, max_level + 1)
        if level not in heading_style_ids
    ]
    if missing_styles:
        raise ValueError(f"缺少标题样式 ID：{missing_styles}")

    marker = _numbering_marker(
        parent_number,
        start_level,
        max_level,
        separator,
    )
    existing_abstracts = [
        abstract
        for abstract in numbering.findall(qn("w:abstractNum"))
        if (
            (name := abstract.find(qn("w:name"))) is not None
            and name.get(qn("w:val")) == marker
        )
    ]
    if len(existing_abstracts) > 1:
        raise RuntimeError(f"作用域编号标记重复：{marker}")
    if existing_abstracts:
        abstract = existing_abstracts[0]
        _validate_scoped_abstract(
            abstract,
            parent_number,
            heading_style_ids,
            start_level=start_level,
            max_level=max_level,
            separator=separator,
        )
        abstract_id = abstract.get(qn("w:abstractNumId"))
        matching_nums = [
            num
            for num in numbering.findall(qn("w:num"))
            if (
                (reference := num.find(qn("w:abstractNumId"))) is not None
                and reference.get(qn("w:val")) == abstract_id
            )
        ]
        if len(matching_nums) != 1:
            raise RuntimeError(
                f"作用域编号 {marker!r} 应当恰好有 1 个编号实例，"
                f"实际找到 {len(matching_nums)} 个"
            )
        return int(matching_nums[0].get(qn("w:numId")))

    template = None
    start_style_id = heading_style_ids[start_level]
    for abstract in numbering.findall(qn("w:abstractNum")):
        for level in abstract.findall(qn("w:lvl")):
            if level.get(qn("w:ilvl")) != str(start_level - 1):
                continue
            paragraph_style = level.find(qn("w:pStyle"))
            if (
                paragraph_style is not None
                and paragraph_style.get(qn("w:val")) == start_style_id
            ):
                template = abstract
                break
        if template is not None:
            break
    if template is None:
        raise RuntimeError(
            f"未找到与 Heading {start_level} 样式关联的编号定义"
        )

    abstract = deepcopy(template)
    abstract_id = _next_id(
        numbering.findall(qn("w:abstractNum")),
        "w:abstractNumId",
    )
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    nsid = abstract.find(qn("w:nsid"))
    if nsid is not None:
        nsid.set(qn("w:val"), f"A15{abstract_id:05X}")
    template_id = abstract.find(qn("w:tmpl"))
    if template_id is not None:
        template_id.set(qn("w:val"), f"A16{abstract_id:05X}")

    name = abstract.find(qn("w:name"))
    if name is None:
        name = OxmlElement("w:name")
        first_level_index = next(
            (
                index
                for index, child in enumerate(abstract)
                if child.tag == qn("w:lvl")
            ),
            len(abstract),
        )
        abstract.insert(first_level_index, name)
    name.set(qn("w:val"), marker)

    for level_number in range(start_level, max_level + 1):
        level_index = level_number - 1
        matching_levels = [
            level
            for level in abstract.findall(qn("w:lvl"))
            if level.get(qn("w:ilvl")) == str(level_index)
        ]
        if len(matching_levels) != 1:
            raise RuntimeError(
                f"模板编号缺少唯一的 Heading {level_number} 层级定义"
            )
        level = matching_levels[0]
        paragraph_style = level.find(qn("w:pStyle"))
        if (
            paragraph_style is None
            or paragraph_style.get(qn("w:val"))
            != heading_style_ids[level_number]
        ):
            raise RuntimeError(
                f"模板编号的 Heading {level_number} 样式关联不正确"
            )
        start = level.find(qn("w:start"))
        if start is None:
            start = OxmlElement("w:start")
            level.insert(0, start)
        start.set(qn("w:val"), "1")
        level_text = level.find(qn("w:lvlText"))
        if level_text is None:
            raise RuntimeError(
                f"模板编号的 Heading {level_number} 缺少 lvlText"
            )
        level_text.set(
            qn("w:val"),
            _level_text(
                parent_number,
                start_level,
                level_number,
                separator,
            ),
        )
        if level_number == start_level:
            restart = level.find(qn("w:lvlRestart"))
            if restart is not None:
                level.remove(restart)

    first_num_index = next(
        (
            index
            for index, child in enumerate(numbering)
            if child.tag == qn("w:num")
        ),
        len(numbering),
    )
    numbering.insert(first_num_index, abstract)

    num_id = _next_id(numbering.findall(qn("w:num")), "w:numId")
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_id))
    num.append(abstract_ref)
    level_override = OxmlElement("w:lvlOverride")
    level_override.set(qn("w:ilvl"), str(start_level - 1))
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "1")
    level_override.append(start_override)
    num.append(level_override)
    numbering.append(num)
    return num_id


def set_paragraph_numbering(
    paragraph,
    num_id: int,
    *,
    level: int = 0,
) -> None:
    paragraph_properties = paragraph._p.get_or_add_pPr()
    numbering_properties = paragraph_properties.find(qn("w:numPr"))
    if numbering_properties is None:
        numbering_properties = OxmlElement("w:numPr")
        paragraph_properties.append(numbering_properties)
    else:
        for child in list(numbering_properties):
            numbering_properties.remove(child)
    level_element = OxmlElement("w:ilvl")
    level_element.set(qn("w:val"), str(level))
    number_id = OxmlElement("w:numId")
    number_id.set(qn("w:val"), str(num_id))
    numbering_properties.append(level_element)
    numbering_properties.append(number_id)


def drop_unused_scoped_heading_numbering(document: DocumentObject) -> int:
    """Remove inserter-owned numbering definitions no longer used by paragraphs."""
    used_num_ids = {
        num_id.get(qn("w:val"))
        for num_id in document._element.findall(
            ".//w:pPr/w:numPr/w:numId",
            document._element.nsmap,
        )
        if num_id.get(qn("w:val")) is not None
    }
    numbering = document.part.numbering_part.element
    scoped_abstract_ids = {
        abstract.get(qn("w:abstractNumId"))
        for abstract in numbering.findall(qn("w:abstractNum"))
        if (
            (name := abstract.find(qn("w:name"))) is not None
            and (name.get(qn("w:val")) or "").startswith(
                f"{SCOPED_NUMBERING_NAME_PREFIX}:"
            )
        )
    }
    removed_abstract_ids: set[str] = set()
    removed_count = 0
    for num in list(numbering.findall(qn("w:num"))):
        num_id = num.get(qn("w:numId"))
        abstract_ref = num.find(qn("w:abstractNumId"))
        abstract_id = (
            abstract_ref.get(qn("w:val"))
            if abstract_ref is not None
            else None
        )
        if (
            abstract_id in scoped_abstract_ids
            and num_id not in used_num_ids
        ):
            numbering.remove(num)
            removed_abstract_ids.add(abstract_id)
            removed_count += 1

    referenced_abstract_ids = {
        abstract_ref.get(qn("w:val"))
        for num in numbering.findall(qn("w:num"))
        if (abstract_ref := num.find(qn("w:abstractNumId"))) is not None
    }
    for abstract in list(numbering.findall(qn("w:abstractNum"))):
        abstract_id = abstract.get(qn("w:abstractNumId"))
        if (
            abstract_id in removed_abstract_ids
            and abstract_id not in referenced_abstract_ids
        ):
            numbering.remove(abstract)
    return removed_count


def validate_scoped_heading_numbering(
    numbering,
    num_id: int,
    parent_number: str,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str = "\u3000",
) -> None:
    abstract = _abstract_for_num_id(numbering, num_id)
    _validate_scoped_abstract(
        abstract,
        parent_number,
        heading_style_ids,
        start_level=start_level,
        max_level=max_level,
        separator=separator,
    )
