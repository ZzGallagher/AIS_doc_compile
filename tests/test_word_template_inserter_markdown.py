from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.word_template_inserter.markdown import parse_generic_markdown


class GenericMarkdownTableTests(unittest.TestCase):
    def _parse_table(self, separator: str):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.md"
            path.write_text(
                "| 列一 | 列二 |\n"
                f"{separator}\n"
                "| 值一 | 值二 |\n",
                encoding="utf-8",
            )
            return parse_generic_markdown(path)

    def test_gfm_table_accepts_one_or_more_hyphens_and_alignment_markers(self):
        for separator in ("|-|-|", "|:--:|:--:|", "|---|:---:|"):
            with self.subTest(separator=separator):
                blocks = self._parse_table(separator)
                self.assertEqual(1, len(blocks))
                self.assertEqual("table", blocks[0]["type"])
                self.assertEqual(
                    [["列一", "列二"], ["值一", "值二"]],
                    blocks[0]["rows"],
                )

    def test_non_delimiter_line_remains_a_paragraph(self):
        blocks = self._parse_table("|:--x|:--x|")
        self.assertEqual(1, len(blocks))
        self.assertEqual("paragraph", blocks[0]["type"])


if __name__ == "__main__":
    unittest.main()
