"""Проверки эмблем, нитей и нативных фрагментов демонстрационного листа."""
import unittest

from src.raster import Raster
from tools.emblem_shapes import W, H, OVAL_SVG, shield, oval, geometry, patch, gradient_colors
from tools.preview_emblem_variants import native_crop


class EmblemVariantsTest(unittest.TestCase):
    def test_shapes_and_requested_settings(self):
        expected = ((shield, 'auto', 'silky', 'rayon'),
                    (oval, 'auto', 'plush', 'rayon'),
                    (geometry, 'short_45', 'macro_relief', 'polyester'),
                    (patch, 'tatami', 'heavy', 'cotton'))
        for design, mode, preset, material in expected:
            layers = design()
            self.assertEqual(layers[0][2:], (mode, preset, material))
            self.assertGreaterEqual(len(layers), 2)
            for mask, colors, _, _, _ in layers:
                self.assertEqual(len(mask), W * H)
                self.assertIn(255, mask)
                self.assertTrue(any(x != 255 for x in mask))
                self.assertTrue(all(x == 255 or x < len(colors) for x in mask))
        self.assertTrue(any(layer[4] == 'metallic' for layer in oval()))
        self.assertTrue(any(layer[2] == 'satin' for layer in patch()))

    def test_gradient_discretization(self):
        self.assertIn('url(#grad)', OVAL_SVG)
        colors = gradient_colors()
        self.assertEqual(len(set(colors)), 8)
        self.assertEqual(colors[0], (7, 18, 61))
        self.assertEqual(colors[-1], (27, 97, 199))

    def test_native_crop(self):
        data = bytearray((i * 17) % 256 for i in range(W * H * 3))
        original = Raster(W, H, data)
        crop = native_crop(original, 70, 80)
        self.assertEqual((crop.width, crop.height), (180, 180))
        for x, y in ((0, 0), (1, 1), (93, 32), (179, 179)):
            self.assertEqual(crop.pixel(x, y), original.pixel(x + 70, y + 80))


if __name__ == '__main__':
    unittest.main()
