from pathlib import Path
import sys

from docx import Document
from docx.oxml.ns import qn


def element_text(element):
    return "".join(element.itertext()).strip()


def sdt_tag(element):
    tag = element.find("./w:sdtPr/w:tag", element.nsmap)
    return tag.get(qn("w:val")) if tag is not None else ""


def paragraph_style_id(element):
    p_style = element.find("./w:pPr/w:pStyle", element.nsmap)
    return p_style.get(qn("w:val")) if p_style is not None else ""


def main():
    docx_path = Path(sys.argv[1])
    document = Document(docx_path)
    body = document._element.body
    children = list(body)
    target_index = None
    for index, child in enumerate(children):
        if child.tag == qn("w:sdt") and sdt_tag(child) == "function_design":
            target_index = index
            break
    if target_index is None:
        raise SystemExit("function_design SDT not found")

    print(f"target_index={target_index}, body_children={len(children)}")
    start = max(0, target_index - 12)
    end = min(len(children), target_index + 13)
    for index in range(start, end):
        child = children[index]
        local = child.tag.split("}")[-1]
        if local == "p":
            detail = f"style={paragraph_style_id(child)!r} text={element_text(child)!r}"
        elif local == "sdt":
            content = child.find("./w:sdtContent", child.nsmap)
            inner = list(content) if content is not None else []
            detail = (
                f"tag={sdt_tag(child)!r} text={element_text(child)!r} "
                f"inner={[x.tag.split('}')[-1] for x in inner]}"
            )
        else:
            detail = f"text={element_text(child)[:100]!r}"
        marker = " <TARGET>" if index == target_index else ""
        print(f"{index:04d} {local}: {detail}{marker}")

    print("\nParagraph styles:")
    for style in document.styles:
        if str(style.type) != "PARAGRAPH (1)":
            continue
        print(
            f"{style.style_id}: name={style.name!r}, "
            f"font={style.font.name!r}, size={style.font.size}"
        )

    print("\nArchitecture SDT inner blocks:")
    architecture = next(
        (
            child
            for child in children
            if child.tag == qn("w:sdt")
            and sdt_tag(child) == "architecture_composition"
        ),
        None,
    )
    if architecture is not None:
        content = architecture.find("./w:sdtContent", architecture.nsmap)
        for index, child in enumerate(list(content)):
            local = child.tag.split("}")[-1]
            if local == "p":
                drawings = child.findall(".//w:drawing", child.nsmap)
                extent = (
                    drawings[0].find(".//wp:extent", child.nsmap)
                    if drawings
                    else None
                )
                size = (
                    (extent.get("cx"), extent.get("cy"))
                    if extent is not None
                    else None
                )
                print(
                    f"{index:02d} p style={paragraph_style_id(child)!r} "
                    f"text={element_text(child)!r} drawing={bool(drawings)} "
                    f"extent={size}"
                )
            else:
                print(f"{index:02d} {local} text={element_text(child)!r}")

    print("\nNearby drawing paragraphs:")
    for index, child in enumerate(children):
        if child.tag != qn("w:p"):
            continue
        drawings = child.findall(".//w:drawing", child.nsmap)
        if drawings:
            extent = drawings[0].find(".//wp:extent", child.nsmap)
            cx = extent.get("cx") if extent is not None else None
            cy = extent.get("cy") if extent is not None else None
            print(
                f"{index:04d}: style={paragraph_style_id(child)!r} "
                f"text={element_text(child)!r} extent=({cx},{cy})"
            )


if __name__ == "__main__":
    main()
