from __future__ import annotations

import hashlib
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
NUMBERING_IDENTITY_RE = re.compile(r"^[0-9A-F]{8}$")


def _next_id(elements, attr_name: str) -> int:
    values = [
        int(element.get(qn(attr_name)))
        for element in elements
        if element.get(qn(attr_name)) is not None
    ]
    return max(values, default=0) + 1


def _numbering_marker(
    parent_number: str | None,
    start_level: int,
    max_level: int,
    separator: str,
) -> str:
    separator_code = separator.encode("unicode_escape").decode("ascii")
    return (
        f"{SCOPED_NUMBERING_NAME_PREFIX}:"
        f"{parent_number if parent_number is not None else '<root>'}:"
        f"{start_level}-{max_level}:{separator_code}"
    )


def _level_text(
    parent_number: str | None,
    start_level: int,
    current_level: int,
    separator: str,
) -> str:
    counters = ".".join(
        f"%{level}" for level in range(start_level, current_level + 1)
    )
    prefix = f"{parent_number}." if parent_number is not None else ""
    return f"{prefix}{counters}{separator}"


def _numbering_identity_values(
    numbering,
    *,
    excluded_abstract=None,
) -> set[str]:
    values: set[str] = set()
    for abstract in numbering.findall(qn("w:abstractNum")):
        if abstract is excluded_abstract:
            continue
        for tag_name in ("w:nsid", "w:tmpl"):
            identity = abstract.find(qn(tag_name))
            value = identity.get(qn("w:val")) if identity is not None else None
            if value:
                values.add(value.upper())
    return values


def _allocate_numbering_identity(
    marker: str,
    identity_type: str,
    reserved_values: set[str],
) -> str:
    attempt = 0
    while True:
        seed = f"{marker}:{identity_type}:{attempt}".encode("utf-8")
        value = hashlib.sha256(seed).hexdigest()[:8].upper()
        if value not in reserved_values:
            reserved_values.add(value)
            return value
        attempt += 1


def _set_abstract_property(abstract, tag_name: str, value: str) -> None:
    property_element = abstract.find(qn(tag_name))
    if property_element is None:
        property_element = OxmlElement(tag_name)
        if tag_name == "w:nsid":
            insert_index = 0
        else:
            following_tags = {
                qn("w:name"),
                qn("w:styleLink"),
                qn("w:numStyleLink"),
                qn("w:lvl"),
            }
            insert_index = next(
                (
                    index
                    for index, child in enumerate(abstract)
                    if child.tag in following_tags
                ),
                len(abstract),
            )
        abstract.insert(insert_index, property_element)
    property_element.set(qn("w:val"), value)


def _assign_scoped_numbering_identities(
    numbering,
    abstract,
    marker: str,
) -> None:
    reserved_values = _numbering_identity_values(
        numbering,
        excluded_abstract=abstract,
    )
    nsid = _allocate_numbering_identity(
        marker,
        "nsid",
        reserved_values,
    )
    template_id = _allocate_numbering_identity(
        marker,
        "tmpl",
        reserved_values,
    )
    _set_abstract_property(abstract, "w:nsid", nsid)
    _set_abstract_property(abstract, "w:tmpl", template_id)


def _validate_scoped_numbering_identities(numbering, abstract) -> None:
    identities: dict[str, str] = {}
    for tag_name in ("w:nsid", "w:tmpl"):
        identity = abstract.find(qn(tag_name))
        value = identity.get(qn("w:val")) if identity is not None else None
        if value is None or not NUMBERING_IDENTITY_RE.fullmatch(value.upper()):
            raise RuntimeError(
                f"作用域编号的 {tag_name.removeprefix('w:')} "
                "必须是 8 位十六进制值"
            )
        identities[tag_name] = value.upper()
    if identities["w:nsid"] == identities["w:tmpl"]:
        raise RuntimeError("作用域编号的 nsid 与 tmpl 不得相同")

    occurrences: dict[str, int] = {}
    for item in numbering.findall(qn("w:abstractNum")):
        for tag_name in ("w:nsid", "w:tmpl"):
            identity = item.find(qn(tag_name))
            value = (
                identity.get(qn("w:val"))
                if identity is not None
                else None
            )
            if value:
                normalized = value.upper()
                occurrences[normalized] = occurrences.get(normalized, 0) + 1
    for tag_name, value in identities.items():
        if occurrences.get(value) != 1:
            raise RuntimeError(
                f"作用域编号的 {tag_name.removeprefix('w:')} "
                f"与现有编号身份冲突：{value}"
            )


def _drop_paragraph_style_links(abstract) -> None:
    for level in abstract.findall(qn("w:lvl")):
        paragraph_style = level.find(qn("w:pStyle"))
        if paragraph_style is not None:
            level.remove(paragraph_style)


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


def _num_for_num_id(numbering, num_id: int):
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
    return matching_nums[0]


def _level_for_num_id(numbering, num_id: int, level: int):
    abstract = _abstract_for_num_id(numbering, num_id)
    matching_levels = [
        item
        for item in abstract.findall(qn("w:lvl"))
        if item.get(qn("w:ilvl")) == str(level)
    ]
    if len(matching_levels) != 1:
        raise RuntimeError(
            f"编号实例 numId={num_id} 缺少唯一的 ilvl={level} 定义"
        )
    return matching_levels[0]


def _style_numbering(
    document: DocumentObject,
    style_id: str | None,
) -> tuple[int, int] | None:
    if not style_id:
        return None
    styles = document.styles.element
    visited: set[str] = set()
    current_style_id = style_id
    while current_style_id:
        if current_style_id in visited:
            raise RuntimeError(f"样式继承存在循环：{current_style_id!r}")
        visited.add(current_style_id)
        matches = [
            style
            for style in styles.findall(qn("w:style"))
            if style.get(qn("w:styleId")) == current_style_id
        ]
        if len(matches) != 1:
            raise RuntimeError(
                f"样式 ID {current_style_id!r} 应当恰好有 1 个定义，"
                f"实际找到 {len(matches)} 个"
            )
        style = matches[0]
        num_pr = style.find(qn("w:pPr") + "/" + qn("w:numPr"))
        if num_pr is not None:
            number_id = num_pr.find(qn("w:numId"))
            level = num_pr.find(qn("w:ilvl"))
            if number_id is None or level is None:
                raise RuntimeError(
                    f"样式 {current_style_id!r} 的编号属性不完整"
                )
            return (
                int(number_id.get(qn("w:val"))),
                int(level.get(qn("w:val"))),
            )
        based_on = style.find(qn("w:basedOn"))
        current_style_id = (
            based_on.get(qn("w:val"))
            if based_on is not None
            else None
        )
    return None


def _effective_paragraph_numbering(
    document: DocumentObject,
    paragraph,
) -> tuple[int, int] | None:
    inherited = _style_numbering(
        document,
        paragraph_style_id(paragraph),
    )
    properties = paragraph.find(qn("w:pPr"))
    direct = (
        properties.find(qn("w:numPr"))
        if properties is not None
        else None
    )
    if direct is None:
        return inherited

    number_id = direct.find(qn("w:numId"))
    level = direct.find(qn("w:ilvl"))
    number_value = (
        int(number_id.get(qn("w:val")))
        if number_id is not None
        else (inherited[0] if inherited is not None else None)
    )
    level_value = (
        int(level.get(qn("w:val")))
        if level is not None
        else (inherited[1] if inherited is not None else None)
    )
    if number_value is None or level_value is None:
        raise RuntimeError("段落级编号属性不完整，且无法从样式继承")
    return number_value, level_value


def find_template_heading_numbering(
    document: DocumentObject,
    *,
    start_level: int = 1,
    max_level: int = 5,
) -> dict[int, int]:
    """Resolve the template's shared Heading numbering instance.

    The generic Markdown profile uses this path when the material starts at
    Heading 1.  Reusing the numbering instance bound to the template styles
    lets inserted headings continue the document's existing outline instead
    of restarting at 1 inside the content control.
    """
    if not 1 <= start_level <= max_level <= 5:
        raise ValueError(
            f"模板标题编号范围必须在 1 到 5 之间：{start_level}-{max_level}"
        )

    style_numbering: dict[int, tuple[int, int]] = {}
    for level in range(start_level, max_level + 1):
        style_id = document.styles[f"Heading {level}"].style_id
        resolved = _style_numbering(document, style_id)
        if resolved is None:
            raise ValueError(
                f"模板缺少 Heading {level} 的共享多级编号定义"
            )
        num_id, ilvl = resolved
        if num_id == 0:
            raise ValueError(
                f"模板 Heading {level} 使用 numId=0，无法接续自动编号"
            )
        expected_level = level - 1
        if ilvl != expected_level:
            raise ValueError(
                f"模板 Heading {level} 的编号层级应为 {expected_level}，"
                f"实际为 {ilvl}"
            )
        style_numbering[level] = resolved

    num_ids = {num_id for num_id, _ in style_numbering.values()}
    if len(num_ids) != 1:
        details = ", ".join(
            f"Heading {level}=numId {num_id}"
            for level, (num_id, _) in style_numbering.items()
        )
        raise ValueError(
            "模板 Heading 1 至 Heading 5 未共享同一个多级编号实例："
            f"{details}"
        )

    num_id = next(iter(num_ids))
    numbering = document.part.numbering_part.element
    for level in range(start_level, max_level + 1):
        try:
            _level_for_num_id(numbering, num_id, level - 1)
        except RuntimeError as exc:
            raise ValueError(
                f"模板共享编号 numId={num_id} 缺少 Heading {level} 的层级定义"
            ) from exc
    return {level: num_id for level in range(start_level, max_level + 1)}


def find_template_heading_numbering_for_content_control(
    document: DocumentObject,
    content_control,
    *,
    start_level: int,
    max_level: int = 5,
) -> dict[int, int]:
    """Resolve template numbering when a child-heading block can continue it.

    Child-only Markdown is safe to bind to the template numbering instance
    only when the template's supported child heading styles share one
    numbering instance and the immediately preceding parent heading uses that
    same instance.  The numeric IDs are resolved from the current document;
    callers must not persist or hard-code them.
    """
    if start_level < 2:
        raise ValueError(
            "只有 Heading 2 至 Heading 5 需要校验内容控件前的父标题"
        )

    heading_num_ids = find_template_heading_numbering(
        document,
        start_level=start_level,
        max_level=max_level,
    )
    parent = _preceding_parent_heading(
        document,
        content_control,
        start_level - 1,
    )
    effective_parent = _effective_paragraph_numbering(document, parent)
    shared_num_id = next(iter(set(heading_num_ids.values())))
    expected_parent = (shared_num_id, start_level - 2)
    if effective_parent != expected_parent:
        raise ValueError(
            "内容控件前的父标题未使用模板 Heading 编号实例，"
            f"期望 {expected_parent}，实际为 {effective_parent}"
        )
    return heading_num_ids


def _numbering_start_value(numbering, num_id: int, level: int) -> int:
    num = _num_for_num_id(numbering, num_id)
    overrides = [
        override
        for override in num.findall(qn("w:lvlOverride"))
        if override.get(qn("w:ilvl")) == str(level)
    ]
    if len(overrides) > 1:
        raise RuntimeError(
            f"编号实例 numId={num_id} 的 ilvl={level} 起始覆盖重复"
        )
    if overrides:
        start_override = overrides[0].find(qn("w:startOverride"))
        if start_override is not None:
            return int(start_override.get(qn("w:val")))

    level_definition = _level_for_num_id(numbering, num_id, level)
    start = level_definition.find(qn("w:start"))
    return int(start.get(qn("w:val"))) if start is not None else 1


def _restart_trigger(numbering, num_id: int, level: int) -> int | None:
    if level == 0:
        return None
    definition = _level_for_num_id(numbering, num_id, level)
    restart = definition.find(qn("w:lvlRestart"))
    if restart is None:
        return level - 1
    value = int(restart.get(qn("w:val")))
    if value == 0:
        return None
    trigger = value - 1
    if not 0 <= trigger < level:
        raise RuntimeError(
            f"编号实例 numId={num_id} 的 ilvl={level} "
            f"包含无效 lvlRestart={value}"
        )
    return trigger


def _format_decimal_level_number(
    numbering,
    num_id: int,
    level: int,
    counters: dict[int, int],
) -> str:
    definition = _level_for_num_id(numbering, num_id, level)
    level_text = definition.find(qn("w:lvlText"))
    if level_text is None:
        raise RuntimeError(
            f"编号实例 numId={num_id} 的 ilvl={level} 缺少 lvlText"
        )
    template = level_text.get(qn("w:val"))
    if not template:
        raise RuntimeError(
            f"编号实例 numId={num_id} 的 ilvl={level} 的 lvlText 为空"
        )

    referenced_levels = {
        int(match.group(1)) - 1
        for match in re.finditer(r"%([1-9])", template)
    }
    if not referenced_levels:
        raise RuntimeError(
            f"编号实例 numId={num_id} 的 ilvl={level} "
            "不包含可解析的数字占位符"
        )
    for referenced_level in referenced_levels:
        if referenced_level > level:
            raise RuntimeError(
                f"编号实例 numId={num_id} 的 ilvl={level} "
                f"引用了更深层级 %{referenced_level + 1}"
            )
        definition_for_token = _level_for_num_id(
            numbering,
            num_id,
            referenced_level,
        )
        number_format = definition_for_token.find(qn("w:numFmt"))
        if (
            number_format is None
            or number_format.get(qn("w:val")) != "decimal"
        ):
            raise RuntimeError(
                "自动父标题只支持十进制章节编号，"
                f"numId={num_id}、ilvl={referenced_level} 不符合要求"
            )
        if referenced_level not in counters:
            raise RuntimeError(
                f"无法解析自动父标题：缺少第 {referenced_level + 1} 级计数"
            )

    rendered = re.sub(
        r"%([1-9])",
        lambda match: str(counters[int(match.group(1)) - 1]),
        template,
    ).strip()
    if not re.fullmatch(r"\d+(?:\.\d+)*", rendered):
        raise RuntimeError(
            f"自动父标题编号解析结果不是十进制章节号：{rendered!r}"
        )
    return rendered


def _preceding_parent_heading(
    document: DocumentObject,
    content_control,
    parent_level: int,
):
    if not 1 <= parent_level <= 4:
        raise ValueError(
            f"父标题级别必须在 1 到 4 之间，实际为 {parent_level}"
        )
    expected_style_id = document.styles[
        f"Heading {parent_level}"
    ].style_id
    previous = content_control.getprevious()
    while previous is not None and previous.tag != qn("w:p"):
        if previous.tag in {qn("w:tbl"), qn("w:sdt")}:
            raise RuntimeError(
                "目标内容控件之前存在表格或内容控件，"
                f"无法唯一定位 Heading {parent_level} 父标题"
            )
        previous = previous.getprevious()
    if previous is None:
        raise RuntimeError(
            f"目标内容控件之前没有 Heading {parent_level} 父标题"
        )
    if paragraph_style_id(previous) != expected_style_id:
        raise RuntimeError(
            f"目标内容控件未紧跟 Heading {parent_level} 父标题"
        )
    return previous


def _resolve_automatic_parent_number(
    document: DocumentObject,
    parent,
    parent_level: int,
) -> str:
    effective = _effective_paragraph_numbering(document, parent)
    if effective is None:
        raise RuntimeError(
            f"Heading {parent_level} 父标题没有可解析的自动编号属性"
        )
    target_num_id, target_level = effective
    if target_num_id == 0:
        raise RuntimeError("自动父标题解析不能使用 numId=0")
    if target_level != parent_level - 1:
        raise RuntimeError(
            f"Heading {parent_level} 父标题的编号层级应为 "
            f"{parent_level - 1}，实际为 {target_level}"
        )

    numbering = document.part.numbering_part.element
    counters: dict[int, int] = {}
    found_parent = False
    for paragraph in document._element.body.iter(qn("w:p")):
        effective_paragraph = _effective_paragraph_numbering(
            document,
            paragraph,
        )
        if (
            effective_paragraph is not None
            and effective_paragraph[0] == target_num_id
        ):
            _, level = effective_paragraph
            if not 0 <= level <= 8:
                raise RuntimeError(
                    f"编号实例 numId={target_num_id} 包含无效层级 {level}"
                )
            counters[level] = (
                counters[level] + 1
                if level in counters
                else _numbering_start_value(
                    numbering,
                    target_num_id,
                    level,
                )
            )
            for deeper_level in list(counters):
                if deeper_level <= level:
                    continue
                trigger = _restart_trigger(
                    numbering,
                    target_num_id,
                    deeper_level,
                )
                if trigger is not None and level <= trigger:
                    del counters[deeper_level]
        if paragraph is parent:
            found_parent = True
            break
    if not found_parent:
        raise RuntimeError("自动父标题不在主文档正文范围内")

    parent_number = _format_decimal_level_number(
        numbering,
        target_num_id,
        target_level,
        counters,
    )
    if len(parent_number.split(".")) != parent_level:
        raise RuntimeError(
            f"Heading {parent_level} 的自动编号层级不匹配："
            f"{parent_number!r}"
        )
    return parent_number


def _validate_scoped_abstract(
    numbering,
    abstract,
    parent_number: str | None,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str,
) -> None:
    _validate_scoped_numbering_identities(numbering, abstract)
    for level in abstract.findall(qn("w:lvl")):
        if level.find(qn("w:pStyle")) is not None:
            raise RuntimeError("作用域编号不得反向绑定段落样式")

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
        if level_number not in heading_style_ids:
            raise RuntimeError(
                f"缺少 Heading {level_number} 的样式 ID"
            )
        start = level.find(qn("w:start"))
        if start is None or start.get(qn("w:val")) != "1":
            raise RuntimeError(
                f"作用域编号的 Heading {level_number} 起始值不正确"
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
    previous = _preceding_parent_heading(
        document,
        content_control,
        parent_level,
    )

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


def find_parent_heading_number(
    document: DocumentObject,
    content_control,
    parent_level: int,
) -> str:
    """Resolve a materialized or automatic parent heading number."""
    parent = _preceding_parent_heading(
        document,
        content_control,
        parent_level,
    )
    effective = _effective_paragraph_numbering(document, parent)
    if effective is not None and effective[0] == 0:
        parent_number = find_materialized_parent_number(
            document,
            content_control,
            parent_level,
        )
        if parent_number is None:
            raise RuntimeError("已禁用自动编号的父标题缺少可见章节号")
        return parent_number
    return _resolve_automatic_parent_number(
        document,
        parent,
        parent_level,
    )


def add_scoped_heading_numbering(
    numbering,
    parent_number: str | None,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str = "\u3000",
) -> int:
    """Create or reuse a real H1-H5 numbering instance."""
    if not 1 <= start_level <= 5:
        raise ValueError(f"起始标题级别必须在 1 到 5 之间：{start_level}")
    if not start_level <= max_level <= 5:
        raise ValueError(
            f"最大标题级别必须在 {start_level} 到 5 之间：{max_level}"
        )
    if parent_number is None:
        if start_level != 1:
            raise ValueError("只有 Heading 1 可以没有外部父编号")
    else:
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
        _drop_paragraph_style_links(abstract)
        _assign_scoped_numbering_identities(numbering, abstract, marker)
        _validate_scoped_abstract(
            numbering,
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

    _drop_paragraph_style_links(abstract)
    _assign_scoped_numbering_identities(numbering, abstract, marker)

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
    _validate_scoped_abstract(
        numbering,
        abstract,
        parent_number,
        heading_style_ids,
        start_level=start_level,
        max_level=max_level,
        separator=separator,
    )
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
    parent_number: str | None,
    heading_style_ids: dict[int, str],
    *,
    start_level: int,
    max_level: int,
    separator: str = "\u3000",
) -> None:
    abstract = _abstract_for_num_id(numbering, num_id)
    _validate_scoped_abstract(
        numbering,
        abstract,
        parent_number,
        heading_style_ids,
        start_level=start_level,
        max_level=max_level,
        separator=separator,
    )


def validate_numbering_instance_levels(
    numbering,
    num_id: int,
    levels: set[int],
) -> None:
    """Validate that a numbering instance defines every requested zero-based level."""
    abstract = _abstract_for_num_id(numbering, num_id)
    for level in sorted(levels):
        matching_levels = [
            item
            for item in abstract.findall(qn("w:lvl"))
            if item.get(qn("w:ilvl")) == str(level)
        ]
        if len(matching_levels) != 1:
            raise RuntimeError(
                f"编号实例 numId={num_id} 缺少唯一的 ilvl={level} 定义"
            )
