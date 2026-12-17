"""Склейка коротких концов без перехода через пустоту или другую метку."""
import unittest

from src.nodes import fill_chevron, fill_satin


class SatinSpanMergeTest(unittest.TestCase):
    def test_merge_actual_remainder(self):
        layout = fill_chevron.describe(25, 1, thickness=5)
        layout.update(texture_preset='silky', fill_mode='satin')
        points = [(x + .5, x, .2) for x in range(25)]
        result = {}
        fill_satin.add_span(result, 0, 0, points, layout, 20)
        self.assertEqual(len(result), 25)
        self.assertEqual({item.k2 for item in result.values()}, {0})
        self.assertEqual({item.length_px for item in result.values()}, {25.0})
        self.assertAlmostEqual(result[0].s_px, .5)
        self.assertAlmostEqual(result[24].s_px, 24.5)

    def test_merge_tail_without_adding_pixels(self):
        layout = fill_chevron.describe(47, 1, thickness=5)
        layout.update(texture_preset='silky', fill_mode='satin')
        points = [(x + .5, x, .2) for x in range(47)]
        result = {}
        fill_satin.add_span(result, 0, 0, points, layout, 20)
        self.assertEqual(set(result), set(range(47)))
        self.assertEqual({result[i].length_px for i in range(20)}, {20})
        self.assertEqual({result[i].length_px for i in range(20, 47)}, {27})
        self.assertEqual(result[19].k2, 0)
        self.assertEqual(result[20].k2, 1)

    def test_disconnected_and_colors_are_separate(self):
        labels = bytearray([0]*5 + [255]*3 + [0]*5 + [1]*5)
        layout = fill_chevron.describe(len(labels), 1, thickness=5)
        layout.update(texture_preset='silky', fill_mode='satin')
        groups = list(fill_satin.spans(labels, len(labels), 1, layout))
        self.assertEqual([len(points) for _, _, points in groups], [5, 5, 5])
        self.assertEqual([label for label, _, _ in groups], [0, 0, 1])
        self.assertEqual(len(fill_satin.prepare(labels, len(labels), 1, layout)), 15)


if __name__ == '__main__':
    unittest.main()
