"""Check Warlock tab detection with independent synthetic markers and tree content."""

import unittest

import numpy as np
from skill_tabs import verify


def frame(tab, icon):
    image = np.zeros((1440, 2560, 3), dtype=np.uint8)
    x = (982, 1180, 1380, 1578)[tab]
    image[196:204, x - 5 : x + 5] = (30, 90, 180)
    y = 290 + (icon // 2) * 200
    x = 955 + (icon % 2) * 300
    image[y : y + 150, x : x + 200] = (160, 135, 120)
    return image


class SkillTabs(unittest.TestCase):
    def setUp(self):
        self.images = [frame(i, i) for i in (0, 1, 2, 3, 0)]

    def test_valid_round_trip(self):
        self.assertEqual(verify(self.images)["return_difference"], 0)

    def test_hover_and_marker_alone_cannot_pass(self):
        self.images[1] = frame(1, 0)
        self.images[1][450:490, 1200:1240] = 235
        self.images[1][452:488, 1202:1238] = 0
        with self.assertRaisesRegex(ValueError, "content"):
            verify(self.images)

    def test_page_changed_but_marker_is_wrong(self):
        for markers in ((0,), (1, 2), ()):
            self.images[1][192:210] = (245, 245, 225)
            for index in markers:
                x = (982, 1180, 1380)[index]
                self.images[1][196:204, x - 5 : x + 5] = (30, 90, 180)
            with (
                self.subTest(markers=markers),
                self.assertRaisesRegex(ValueError, "selection"),
            ):
                verify(self.images)

    def test_failure_to_restore_contents(self):
        self.images[-1] = frame(0, 2)
        with self.assertRaisesRegex(ValueError, "return"):
            verify(self.images)

    def test_reject_missing_or_rescaled_screenshot(self):
        with self.assertRaises(ValueError):
            verify(self.images[:-1])
        self.images[0] = self.images[0][::2, ::2]
        with self.assertRaises(ValueError):
            verify(self.images)


if __name__ == "__main__":
    unittest.main()
