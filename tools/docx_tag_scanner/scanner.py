"""DOCX content-control Tag scanning implementation.

The scanner reads the OOXML package directly, so it does not require Word,
WPS, python-docx, or any other third-party package.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET


WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
SDT_PROPERTIES = f"{{{WORD_NAMESPACE}}}sdtPr"
TAG_ELEMENT = f"{{{WORD_NAMESPACE}}}tag"
TAG_VALUE = f"{{{WORD_NAMESPACE}}}val"


class DocxScanError(Exception):
    """Raised when a DOCX package cannot be read as OOXML."""


@dataclass(frozen=True)
class ScanResult:
    """The result for one DOCX file."""

    path: Path
    count: int | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class MultiScanResult:
    """The result for one DOCX file and several requested Tags."""

    path: Path
    counts: dict[str, int] | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def scan_docx(path: Path, target_tag: str) -> int:
    """Return the number of exact matches for ``target_tag`` in ``path``.

    A match is one ``w:tag`` element with an exact ``w:val`` value inside a
    Word content-control properties element (``w:sdtPr``). All XML parts in
    the DOCX package are checked, including headers, footers, footnotes, and
    comments when present.
    """

    if not target_tag:
        raise ValueError("target_tag 不能为空")

    return scan_docx_tags(path, {target_tag})[target_tag]


def scan_docx_tags(path: Path, target_tags: set[str]) -> dict[str, int]:
    """Return exact match counts for all ``target_tags`` in one DOCX.

    The package is opened and its XML parts are parsed only once, which is
    useful for the GUI when the user enters several Tags.
    """

    if not target_tags or any(not tag for tag in target_tags):
        raise ValueError("target_tags 不能为空")

    counts = {tag: 0 for tag in target_tags}
    try:
        with zipfile.ZipFile(path, "r") as package:
            for member in package.infolist():
                if member.is_dir() or not member.filename.lower().endswith(".xml"):
                    continue
                try:
                    root = ET.fromstring(package.read(member))
                except ET.ParseError as exc:
                    raise DocxScanError(
                        f"XML 部件解析失败：{member.filename}（{exc}）"
                    ) from exc

                for properties in root.iter(SDT_PROPERTIES):
                    for element in properties:
                        if element.tag != TAG_ELEMENT:
                            continue
                        value = element.attrib.get(TAG_VALUE)
                        if value in counts:
                            counts[value] += 1
        return counts
    except zipfile.BadZipFile as exc:
        raise DocxScanError(f"不是有效的 DOCX/ZIP 文件（{exc}）") from exc
    except OSError as exc:
        raise DocxScanError(f"文件读取失败（{exc}）") from exc


def scan_directory(root: Path, target_tag: str) -> list[ScanResult]:
    """Recursively scan all non-temporary DOCX files below ``root``."""

    if not root.exists():
        raise FileNotFoundError(f"扫描目录不存在：{root}")
    if not root.is_dir():
        raise NotADirectoryError(f"扫描路径不是目录：{root}")

    paths = sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".docx"
            and not path.name.startswith("~$")
        ),
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )

    results: list[ScanResult] = []
    for path in paths:
        try:
            count = scan_docx(path, target_tag)
        except (DocxScanError, OSError) as exc:
            results.append(ScanResult(path=path, count=None, error=str(exc)))
        else:
            results.append(ScanResult(path=path, count=count))
    return results


def scan_directory_tags(root: Path, target_tags: set[str]) -> list[MultiScanResult]:
    """Recursively scan all non-temporary DOCX files for several Tags."""

    if not root.exists():
        raise FileNotFoundError(f"扫描目录不存在：{root}")
    if not root.is_dir():
        raise NotADirectoryError(f"扫描路径不是目录：{root}")
    if not target_tags or any(not tag for tag in target_tags):
        raise ValueError("target_tags 不能为空")

    paths = sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".docx"
            and not path.name.startswith("~$")
        ),
        key=lambda path: path.relative_to(root).as_posix().casefold(),
    )

    results: list[MultiScanResult] = []
    for path in paths:
        try:
            counts = scan_docx_tags(path, target_tags)
        except (DocxScanError, OSError) as exc:
            results.append(MultiScanResult(path=path, counts=None, error=str(exc)))
        else:
            results.append(MultiScanResult(path=path, counts=counts))
    return results
