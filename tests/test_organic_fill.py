"""Проверки живых рядов и устойчивости их освещения."""
import math
import unittest

from src.nodes import fill_chevron, fill_tatami, fill_interlock, satin_phase, stitch
from src.thread_config import (MacroShader, ORGANIC_ANGLE, TEXTURE_PRESETS,
                               graphite_ridge)


class OrganicFillTest(unittest.TestCase):
    def test_lengths_and_continuity(self):
        widths = []
        for row in range(-20, 20):
            for col in range(-20, 20):
                left = fill_tatami._boundary(row, col, 10.0)
                right = fill_tatami._boundary(row, col + 1, 10.0)
                widths.append(right - left)
                self.assertGreaterEqual(right - left, 7.0)
                self.assertLessEqual(right - left, 13.0)
                self.assertEqual(fill_tatami._interval(row, (left + right) / 2, 10.0),
                                 (col, left, right))
        self.assertGreater(max(widths) - min(widths), 4.0)
        phases = {fill_tatami._boundary(row, 0, 10.0) for row in range(20)}
        self.assertGreater(len(phases), 18)
        w = 41
        labels = bytearray(0 if 10 <= math.hypot(x-20, y-20) <= 15 else 255
                           for y in range(w) for x in range(w))
        normals = {i: ((i%w-20)/math.hypot(i%w-20, i//w-20),
                       (i//w-20)/math.hypot(i%w-20, i//w-20))
                   for i, label in enumerate(labels) if label == 0}
        phase = satin_phase.integrate(labels, w, w, normals, 3.0)
        delta = (phase[20*w+33]-phase[19*w+33]+1.5) % 3.0 - 1.5
        self.assertAlmostEqual(abs(delta), 1.0, delta=.5)

    def test_samples_are_repeatable_for_both_modes(self):
        w = h = 80
        labels = bytearray(0 if 5 <= x < 75 and 5 <= y < 75 else 255
                           for y in range(h) for x in range(w))
        layout = fill_chevron.describe(w, h, thickness=4, angle_deg=45)
        for mode in ('short_45', 'tatami'):
            a = fill_tatami.prepare(labels, w, h, layout, 12, mode)
            b = fill_tatami.prepare(labels, w, h, layout, 12, mode)
            self.assertEqual(a, b)
            lights = {round(sample.extra, 6) for sample in a.values()}
            self.assertGreater(len(lights), 20)
            self.assertTrue(all(.94 <= value <= 1.06 for value in lights))

    def test_angle_and_light(self):
        layout = {'row_gap': 4.0}
        tilts, lights = [], []
        for col in range(-30, 30):
            left, right = (fill_tatami._boundary(1, col, 12.0),
                           fill_tatami._boundary(1, col + 1, 12.0))
            a = fill_tatami._organic_sample(0, 1, left + 0.1, 6.0, layout,
                                             12.0, -1000, 1000)
            b = fill_tatami._organic_sample(0, 1, right - 0.1, 6.0, layout,
                                             12.0, -1000, 1000)
            tilts.append(math.degrees(math.atan((a.v_px - b.v_px) / (right - left - .2))))
            self.assertAlmostEqual(a.extra, b.extra)
            lights.append(a.extra)
        self.assertLessEqual(max(map(abs, tilts)), ORGANIC_ANGLE)
        self.assertGreater(max(tilts) - min(tilts), 2.0)
        self.assertLess(min(lights), .95)
        self.assertGreater(max(lights), 1.05)

    def test_shader_uses_brightness(self):
        layout = {'row_gap': 4.0}
        sample = fill_tatami._organic_sample(0, 1, 1.0, 6.0, layout, 12.0, -100, 100)
        macro = MacroShader(None, 4.0, 'rayon', 'enhanced')
        classic = stitch.Shader(None, 4.0, 'rayon', quality='enhanced')
        sample.extra = .94
        dark = macro.rgba((120, 90, 60), sample)[0]
        dark_classic = classic.rgba((120, 90, 60), tuple(sample))[0]
        sample.extra = 1.06
        bright = macro.rgba((120, 90, 60), sample)[0]
        bright_classic = classic.rgba((120, 90, 60), tuple(sample))[0]
        self.assertIsNotNone(dark)
        self.assertGreater(sum(bright), sum(dark))
        self.assertGreater(sum(bright_classic), sum(dark_classic))


    def test_overlap_and_relief(self):
        layout = {'row_gap': 4.0}
        joint = fill_tatami._boundary(3, 4, 12.0)
        sample = fill_tatami._organic_sample(0, 3, joint + .2, 14.0, layout,
                                              12.0, -1000, 1000)
        self.assertIsNotNone(sample.under)
        self.assertAlmostEqual(sample.under.length_px - sample.under.s_px, .35)
        outside = fill_tatami._organic_sample(0, 3, joint + .6, 14.0, layout,
                                               12.0, -1000, 1000)
        self.assertIsNone(outside.under)
        clipped = fill_tatami._organic_sample(0, 3, joint + .2, 14.0, layout,
                                               12.0, joint, 1000)
        self.assertIsNone(clipped.under)
        shader = MacroShader(None, 4, 'rayon', 'enhanced')
        previous = (shader.kernel.short_45, shader.kernel.puncture_k)
        px, alpha = fill_tatami.shade_layers(shader, (120, 90, 60), sample)
        self.assertIsNotNone(px)
        self.assertGreater(alpha, 0)
        self.assertEqual((shader.kernel.short_45, shader.kernel.puncture_k), previous)
        under = sample.under
        sample.under = None
        plain = fill_tatami.shade_layers(shader, (120, 90, 60), sample)
        sample.under = under
        self.assertNotEqual((px, alpha), plain)
        w = h = 32
        labels = bytearray((0 if x < 16 else 1) if 4 <= x < 28 and 4 <= y < 28 else 255
                           for y in range(h) for x in range(w))
        geometry = fill_chevron.describe(w, h, thickness=4, angle_deg=0)
        geometry.update(texture_preset='silky', fill_mode='tatami')
        samples = fill_tatami.prepare(labels, w, h, geometry, 16, 'tatami', 4)
        marked, pairs = fill_interlock.interlock(labels, [(180, 40, 30), (200, 160, 30)],
                                                samples, geometry)
        self.assertEqual(marked, labels)
        self.assertTrue(all(hasattr(value, 'length_px') for value in samples.values()))
        self.assertTrue(any(isinstance(value, fill_interlock.SeamSample)
                            for value in pairs.values()))
        self.assertTrue(all(labels[i] != 255 for i in pairs))

    def test_end_and_valley_are_darker(self):
        layout = {'row_gap': 4.0}
        left = fill_tatami._boundary(2, 2, 12.0)
        right = fill_tatami._boundary(2, 3, 12.0)
        shader = MacroShader(None, 4, 'rayon', 'detailed')
        def pixel(along, across):
            sample = fill_tatami._organic_sample(0, 2, along, across, layout,
                                                  12.0, -1000, 1000)
            rgb, _ = fill_tatami.shade_layers(shader, (130, 100, 80), sample)
            return rgb
        center = pixel((left + right) / 2, 10.0)
        end = pixel(left + .1, 10.0)
        valley = pixel((left + right) / 2, 11.6)
        self.assertGreater(sum(center), sum(end))
        self.assertGreater(sum(center), sum(valley))


    def test_preset_geometry_and_dark_highlight(self):
        layout = fill_chevron.describe(120, 50, thickness=3, angle_deg=0)
        labels = bytearray([0] * (120 * 50))
        lengths = []
        for name, config in TEXTURE_PRESETS.items():
            samples = fill_tatami.prepare(labels, 120, 50,
                dict(layout, texture_preset=name), 16, 'short_45', 3)
            full = [s.length_px for s in samples.values()
                    if s.length_px > config['length'] * 3 * .8]
            self.assertTrue(full)
            self.assertLessEqual(max(full), config['length'] * 3 * 1.3 + .550001)
            self.assertTrue(all(s.preset == name for s in samples.values()))
            lengths.append(sum(full) / len(full))
        self.assertGreater(lengths[0], lengths[1])
        self.assertGreater(lengths[1], lengths[2])
        self.assertGreater(lengths[3], lengths[1])
        sample = MacroShader(None, 3, 'rayon', 'enhanced')._sample(next(iter(samples.values())))
        sample.u, sample.s_px = -.2, 6
        bright = graphite_ridge(sample, (0, 0, 0), (0, 0, 0))
        sample.u = .9
        edge = graphite_ridge(sample, (0, 0, 0), (0, 0, 0))
        self.assertGreater(sum(bright), sum(edge) + 50)
        self.assertEqual(graphite_ridge(sample, (70, 70, 70), (8, 8, 8)), (8, 8, 8))


if __name__ == '__main__':
    unittest.main()
