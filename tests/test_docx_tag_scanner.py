from __future__ import annotations

from pathlib import Path
import zipfile

from tools.docx_tag_scanner.gui import parse_tags
from tools.docx_tag_scanner.scanner import scan_directory, scan_docx, scan_docx_tags


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _write_docx(path: Path, xml_parts: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, content in xml_parts.items():
            package.writestr(name, content)


def _sdt(tag: str) -> str:
    return f'<w:sdt><w:sdtPr><w:tag w:val="{tag}"/></w:sdtPr></w:sdt>'


def test_scan_docx_counts_exact_tags_across_xml_parts(tmp_path: Path) -> None:
    docx = tmp_path / "sample.docx"
    _write_docx(
        docx,
        {
            "word/document.xml": (
                f'<w:document xmlns:w="{W_NS}">{_sdt("target")}{_sdt("target")}'
                f"{_sdt('target_extra')}</w:document>"
            ),
            "word/header1.xml": (
                f'<w:hdr xmlns:w="{W_NS}">{_sdt("target")}</w:hdr>'
            ),
        },
    )

    assert scan_docx(docx, "target") == 3


def test_scan_docx_tags_counts_several_tags_in_one_read(tmp_path: Path) -> None:
    docx = tmp_path / "several.docx"
    _write_docx(
        docx,
        {
            "word/document.xml": (
                f'<w:document xmlns:w="{W_NS}">{_sdt("one")}{_sdt("two")}'
                f"{_sdt('one')}</w:document>"
            )
        },
    )

    assert scan_docx_tags(docx, {"one", "two"}) == {"one": 2, "two": 1}


def test_parse_tags_supports_paste_and_multiple_delimiters() -> None:
    assert parse_tags("one, two；three\nfour,one") == ["one", "two", "three", "four"]


def test_scan_directory_is_recursive_and_skips_lock_files(tmp_path: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    _write_docx(
        nested / "found.docx",
        {"word/document.xml": f'<w:document xmlns:w="{W_NS}">{_sdt("target")}</w:document>'},
    )
    _write_docx(
        tmp_path / "~$locked.docx",
        {"word/document.xml": f'<w:document xmlns:w="{W_NS}">{_sdt("target")}</w:document>'},
    )

    results = scan_directory(tmp_path, "target")

    assert [result.path.name for result in results] == ["found.docx"]
    assert results[0].count == 1


def test_scan_directory_reports_invalid_docx_without_stopping(tmp_path: Path) -> None:
    valid = tmp_path / "valid.docx"
    _write_docx(
        valid,
        {"word/document.xml": f'<w:document xmlns:w="{W_NS}"></w:document>'},
    )
    invalid = tmp_path / "invalid.docx"
    invalid.write_bytes(b"not a zip")

    results = scan_directory(tmp_path, "target")

    assert len(results) == 2
    assert results[0].path.name == "invalid.docx"
    assert results[0].error
    assert results[1].path.name == "valid.docx"
    assert results[1].count == 0
