from __future__ import annotations

import zipfile
from pathlib import Path

from docx.document import Document as DocumentObject
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from lxml import etree


def embedded_image_relationship_ids(element) -> set[str]:
    relationship_ids = set()
    for blip in element.iter(qn("a:blip")):
        relationship_id = blip.get(qn("r:embed"))
        if relationship_id:
            relationship_ids.add(relationship_id)
    return relationship_ids


def drop_replaced_image_relationships(
    document: DocumentObject,
    old_relationship_ids: set[str],
) -> set[str]:
    """Drop images removed from a control when no other drawing uses them."""
    used_relationship_ids = embedded_image_relationship_ids(document._element)
    candidate_parts: set[str] = set()

    for relationship_id in old_relationship_ids:
        if relationship_id in used_relationship_ids:
            continue
        relationship = document.part.rels.get(relationship_id)
        if (
            relationship is None
            or relationship.is_external
            or relationship.reltype != RT.IMAGE
        ):
            continue
        candidate_parts.add(str(relationship.target_part.partname).lstrip("/"))
        document.part.drop_rel(relationship_id)

    still_referenced_parts = {
        str(relationship.target_part.partname).lstrip("/")
        for relationship in document.part.rels.values()
        if not relationship.is_external and relationship.reltype == RT.IMAGE
    }
    return candidate_parts - still_referenced_parts


def _content_types_with_images(
    original_content_types: bytes,
    image_parts: dict[str, tuple[bytes, str]],
) -> bytes:
    root = etree.fromstring(original_content_types)
    namespace = "http://schemas.openxmlformats.org/package/2006/content-types"
    existing_defaults = {
        element.get("Extension", "").lower()
        for element in root.findall(f"{{{namespace}}}Default")
    }
    changed = False
    for part_name, (_, content_type) in sorted(image_parts.items()):
        extension = Path(part_name).suffix.lstrip(".").lower()
        if not extension or extension in existing_defaults:
            continue
        default = etree.Element(f"{{{namespace}}}Default")
        default.set("Extension", extension)
        default.set("ContentType", content_type)
        root.append(default)
        existing_defaults.add(extension)
        changed = True
    if not changed:
        return original_content_types
    return etree.tostring(
        root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )


def _xml_bytes(element) -> bytes:
    return etree.tostring(
        element,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )


def save_targeted_package(
    document: DocumentObject,
    original_path: Path,
    output_path: Path,
    *,
    removed_image_parts: set[str] | None = None,
    include_images: bool = True,
    include_relationships: bool = True,
    include_numbering: bool = False,
    include_settings: bool = False,
) -> None:
    """Preserve the original package and replace only intentionally edited parts."""
    removed_image_parts = removed_image_parts or set()
    relationships_xml = document.part.rels.xml
    if isinstance(relationships_xml, str):
        relationships_xml = relationships_xml.encode("utf-8")

    image_parts: dict[str, tuple[bytes, str]] = {}
    if include_images:
        for relationship in document.part.rels.values():
            if relationship.is_external or relationship.reltype != RT.IMAGE:
                continue
            image_part = relationship.target_part
            part_name = str(image_part.partname).lstrip("/")
            image_parts[part_name] = (image_part.blob, image_part.content_type)

    with zipfile.ZipFile(original_path, "r") as source_zip:
        replacements: dict[str, bytes] = {
            "word/document.xml": _xml_bytes(document._element),
            "[Content_Types].xml": _content_types_with_images(
                source_zip.read("[Content_Types].xml"),
                image_parts,
            ),
            **{name: blob for name, (blob, _) in image_parts.items()},
        }
        if include_relationships:
            replacements["word/_rels/document.xml.rels"] = relationships_xml
        if include_numbering:
            numbering_part = document.part.numbering_part
            replacements[str(numbering_part.partname).lstrip("/")] = _xml_bytes(
                numbering_part.element
            )
        if include_settings:
            settings_part = document.part.part_related_by(RT.SETTINGS)
            replacements[str(settings_part.partname).lstrip("/")] = _xml_bytes(
                document.settings._element
            )

        original_names = set(source_zip.namelist())
        with zipfile.ZipFile(
            output_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            allowZip64=True,
        ) as output_zip:
            for item in source_zip.infolist():
                if item.filename in removed_image_parts:
                    continue
                payload = replacements.get(item.filename)
                if payload is None:
                    payload = source_zip.read(item.filename)
                output_zip.writestr(item, payload)

            for name, payload in replacements.items():
                if name not in original_names:
                    output_zip.writestr(name, payload)
