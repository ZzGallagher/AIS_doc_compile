from __future__ import annotations

import unittest

from tools.word_template_inserter.profiles.generic import fit_image_extent


class ImageExtentTests(unittest.TestCase):
    def test_height_limit_reduces_tall_image_proportionally(self):
        width, height = fit_image_extent(
            4_105_000,
            6_918_000,
            max_width=4_105_000,
            max_height=6_100_000,
        )

        self.assertEqual(height, 6_100_000)
        self.assertAlmostEqual(
            width / height,
            4_105_000 / 6_918_000,
            places=6,
        )

    def test_width_limit_reduces_wide_image_proportionally(self):
        width, height = fit_image_extent(
            5_000_000,
            4_000_000,
            max_width=4_000_000,
            max_height=6_100_000,
        )

        self.assertEqual((width, height), (4_000_000, 3_200_000))

    def test_smaller_image_is_not_enlarged(self):
        width, height = fit_image_extent(
            3_000_000,
            4_000_000,
            max_width=4_000_000,
            max_height=6_100_000,
        )

        self.assertEqual((width, height), (3_000_000, 4_000_000))

    def test_non_positive_limit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "最大高度"):
            fit_image_extent(
                3_000_000,
                4_000_000,
                max_width=4_000_000,
                max_height=0,
            )


if __name__ == "__main__":
    unittest.main()
