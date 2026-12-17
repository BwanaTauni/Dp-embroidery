"""Независимые проверки физической настройки и геометрии перекрытия."""
import math
import unittest

from src.physical_config import THREAD_MATERIALS, TEXTURE_PRESETS, capsule_height, merged_physics
from src.thread_config import MacroShader
from src.nodes import fill_chevron, fill_tatami, layer_shadow
from src.raster import Raster
from tools.preview_macro_matrix import MODE_TITLES, PRESET_TITLES, MATERIAL_TITLES
from tools.catalog_art import GLYPHS


class PhysicalCalibrationTest(unittest.TestCase):
    def test_presets(self):
        keys = ('w_mult', 'spec_pow', 'spec_gain', 'twist_amp', 'twist_pitch_px',
                'ao_floor', 'h_scale', 'fuzz', 'puncture_k')
        expected = {
            'silky': (1, 56, .55, .05, 18, .82, 1, 0, .25),
            'plush': (1.08, 28, .38, .07, 20, .70, 1.35, .03, .20),
            'heavy': (1.25, 10, .14, .11, 14, .78, 1.10, .12, .30),
            'macro_relief': (1, 72, .68, .04, 16, .75, 1.15, 0, .75),
        }
        for name, values in expected.items():
            self.assertEqual(tuple(TEXTURE_PRESETS[name][k] for k in keys), values)

    def test_materials_and_limits(self):
        keys = ('spec_gain_mult', 'spec_pow_mult', 'twist_amp_mult', 'fuzz_add', 'w_mult')
        expected = {'polyester': (1, 1, 1, 0, 1), 'rayon': (1.25, 1.15, .8, 0, .97),
                    'cotton': (.45, .55, 1.3, .08, 1.05),
                    'metallic': (1.6, 1.8, .5, 0, .92)}
        for name, values in expected.items():
            self.assertEqual(tuple(THREAD_MATERIALS[name][k] for k in keys), values)
        combined = merged_physics('macro_relief', 'metallic')
        self.assertEqual((combined['spec_pow'], combined['spec_gain']), (120, .95))
        self.assertEqual(merged_physics('heavy', 'cotton')['fuzz'], .20)

    def test_capsule_profile(self):
        p = merged_physics('plush', 'polyester')
        self.assertAlmostEqual(capsule_height(0, 5, 10, p), 1.35)
        self.assertAlmostEqual(capsule_height(0, 0, 10, p), 1.35 * (1 - .2 * .6))
        self.assertEqual(capsule_height(1, 5, 10, p), 0)
        self.assertAlmostEqual(capsule_height(.6, 5, 10, p), 1.35 * math.sqrt(1 - .6 ** 2))
        physical = dict(p, width_px=4.0)
        self.assertEqual(capsule_height(0, 0, 10, physical), 0)
        self.assertAlmostEqual(capsule_height(0, 5, 10, physical), 1.35)
        self.assertGreater(capsule_height(0, 1, 10, physical), 0)
        self.assertLess(capsule_height(0, 1, 10, physical), 1.35)

    def test_underlay_and_heights(self):
        w = h = 60
        labels = bytearray(0 if 4 <= x < 56 and 4 <= y < 56 else 255
                           for y in range(h) for x in range(w))
        layout = fill_chevron.describe(w, h, thickness=6, angle_deg=45)
        layout.update(texture_preset='silky', fill_mode='tatami')
        samples = fill_tatami.prepare(labels, w, h, layout, 18, 'tatami', 6)
        interior = [(i, s) for i, s in samples.items()
                    if isinstance(s, fill_tatami.OrganicSample) and s.underlay is not None]
        self.assertTrue(interior)
        self.assertTrue(all(s.underlay.width_scale == .85 and s.underlay.height_scale == .85
                            for _, s in interior))
        shader = MacroShader(None, 6, 'rayon', 'enhanced')
        heights = [-1.0] * (w * h)
        for index, sample in interior:
            pixel, alpha = fill_tatami.shade_layers(shader, (30, 160, 80), sample, heights, index)
            if pixel and alpha:
                self.assertGreater(heights[index], 0)
                break
        else:
            self.fail('Нет видимых стежков с высотой')

    def test_matrix_labels(self):
        image = Raster.solid(12, 12, (200, 200, 200))
        mask = Raster.solid(3, 3, (255, 255, 255), alpha=128)
        receiver = [10.0] * 144
        receiver[6*12+6] = 0.0
        layer_shadow.cast(image, mask, receiver, 1.0, 3, 3, height_map=[2.0]*9)
        self.assertLess(image.rgb[3*(6*12+6)], 200)
        self.assertEqual(image.rgb[3*(6*12+7)], 200)
        self.assertEqual(receiver[3*12+3], 10.0)
        self.assertEqual(receiver[6*12+6], 0.0)
        for title in (*MODE_TITLES, *PRESET_TITLES, *MATERIAL_TITLES,
                      'ВЕЛИКИЙ И МОГУЧИЙ / Ж Ф Щ Э'):
            self.assertFalse(set(title) - GLYPHS.keys())


if __name__ == '__main__':
    unittest.main()
