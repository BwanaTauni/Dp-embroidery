"""Независимые проверки длин стежков, кончиков и острых вершин."""
import math
import unittest

from src.nodes import corner_fan, fill_chevron, fill_satin, fill_tatami
from src.physical_config import merged_physics, stitch_profile
from src.thread_config import MacroShader


class Phase20BTest(unittest.TestCase):
    def test_short_satin_and_groove(self):
        p = dict(merged_physics('silky', 'rayon'), name='silky')
        end = stitch_profile(1, 0, 0, 10, 5, p, 'satin')
        middle = stitch_profile(1, 0, 5, 10, 5, p, 'satin')
        self.assertEqual(end, middle)
        self.assertLess(stitch_profile(1, 0, 0, 30, 5, p, 'satin'), end)
        core = stitch_profile(1, 0, 15, 30, 5, p, 'tatami')
        edge = stitch_profile(math.sqrt(1 - .92 ** 2), .92, 15, 30, 5, p, 'tatami')
        self.assertLess(edge, core)

    def test_satin_minimum_and_mode(self):
        width = height = 40
        labels = bytearray(0 if 15 <= x < 21 and 5 <= y < 35 else 255
                           for y in range(height) for x in range(width))
        layout = fill_chevron.describe(width, height, thickness=5)
        layout.update(texture_preset='silky', fill_mode='satin')
        samples = fill_tatami.prepare(labels, width, height, layout, 24, 'satin', 5)
        self.assertTrue(samples)
        self.assertTrue(all(s.length_px >= 12 for s in samples.values()))
        source = next(iter(samples.values()))
        shader = MacroShader(None, 5, 'rayon', 'enhanced')
        shader.rgba((90, 70, 50), source)
        self.assertEqual(shader.kernel.fill_mode, 'satin')

    def test_sharp_triangle_fan(self):
        w = h = 80
        labels = bytearray(0 if 10 <= y < 70 and abs(x-40) < (y-9)*.38 else 255
                           for y in range(h) for x in range(w))
        points = corner_fan.vertices(labels, w, h, 5)
        self.assertTrue(any(abs(x-40) < 5 and y < 20 for x, y, _, _ in points))
        layout = fill_chevron.describe(w, h, thickness=5)
        layout.update(texture_preset='silky', fill_mode='tatami')
        samples = corner_fan.apply({}, labels, w, h, layout)
        self.assertTrue(samples)
        self.assertTrue(all(labels[i] == 0 and sample.length_px >= 12
                            for i, sample in samples.items()))
        self.assertEqual(corner_fan.run(b'example'), b'example')


if __name__ == '__main__':
    unittest.main()
