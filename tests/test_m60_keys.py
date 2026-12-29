# -*- coding: utf-8 -*-
import unittest

from m60studio.core.m60_keys import (
    BY_DISPLAY,
    BY_LABEL,
    BY_MATRIX,
    COORDS,
    KEYS,
    KEY_NAME,
    NKRO_TARGETS,
)


class KeymapTest(unittest.TestCase):
    def test_counts_and_uniqueness(self):
        self.assertEqual(len(KEYS), 61)
        self.assertEqual(len(set(COORDS)), 61)
        self.assertEqual(sorted(COORDS), list(range(61)))
        self.assertEqual(len(BY_MATRIX), 61)
        self.assertEqual(len(BY_LABEL), 61)
        self.assertEqual(len(BY_DISPLAY), 61)

    def test_known_matrix_indices(self):
        self.assertEqual(BY_MATRIX[1].display, "1")
        self.assertEqual(BY_MATRIX[10].display, "0")
        self.assertEqual(BY_MATRIX[26].display, "Q")
        self.assertEqual(BY_MATRIX[52].display, "LShift")
        self.assertEqual(BY_MATRIX[60].display, "RCtrl")
        self.assertEqual(BY_MATRIX[41].display, "RShift")
        self.assertEqual(BY_MATRIX[42].display, "/")
        self.assertEqual(BY_MATRIX[43].display, ".")
        self.assertEqual(BY_MATRIX[56].display, "Space")

    def test_nkro_targets_exist_and_are_number_row(self):
        self.assertEqual(NKRO_TARGETS, tuple("1234567890"))
        for t in NKRO_TARGETS:
            self.assertIn(t, BY_DISPLAY)
            key = BY_DISPLAY[t]
            self.assertEqual(key.y, 0.0)
            self.assertEqual(key.w, 1.0)

    def test_geometry_covers_15u(self):
        for row in range(5):
            keys = [k for k in KEYS if k.y == row]
            right = max(k.x + k.w for k in keys)
            self.assertAlmostEqual(right, 15.0)
        bottom = [k.display for k in KEYS if k.y == 4.0]
        self.assertEqual(bottom, ["LCtrl", "LGui", "LAlt", "Space", "RAlt", "Menu", "Fn", "RCtrl"])

    def test_key_names_match_firmware_order(self):
        self.assertEqual(KEY_NAME[0], "ESC")
        self.assertEqual(KEY_NAME[52], "RSHIFT")
        self.assertEqual(KEY_NAME[53], "LCTRL")


if __name__ == "__main__":
    unittest.main()
