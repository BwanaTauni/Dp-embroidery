"""Физика тканей и стежков поверх совместимого двигателя."""
import tempfile
import unittest
from pathlib import Path

import src.engine as engine
import src.nodes.fabric as fabric
import src.nodes.fill_chevron as chevron
import src.nodes.fill_satin as satin
import src.nodes.fill_tatami as tatami
import src.nodes.materials as materials
from src.errors import ChevronError

ROOT = Path(__file__).resolve().parent.parent


class Phase4Test(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        path = Path(self.temp.name) / 'drawing.svg'
        path.write_text('<svg width="64" height="64">'
                        '<rect width="64" height="64" fill="#fff"/>'
                        '<rect x="8" y="8" width="48" height="48" fill="#f00"/>'
                        '</svg>', encoding='utf-8', newline='\n')
        self.request = {'version': 1, 'input': str(path), 'width': 64,
                        'height': 64, 'colors': 2, 'fit': 'stretch'}

    def render(self, **options):
        return engine.pipeline(dict(self.request, **options))

    def test_solid_background_and_transparency(self):
        _, skipped, result = self.render(skip_bg=True)
        _, sewn, sewn_result = self.render(skip_bg=False)
        self.assertEqual(len(result['palette']), 1)
        self.assertEqual(len(sewn_result['palette']), 2)
        self.assertEqual(tuple(skipped.rgb[:3]), fabric.color_at(0, 0, 'felt_dark'))
        self.assertNotEqual(skipped.digest(), sewn.digest())
        path = Path(self.temp.name) / 'transparent.svg'
        path.write_text('<svg width="8" height="8">'
                        '<rect x="2" y="2" width="4" height="4" fill="#f00"/>'
                        '</svg>', encoding='utf-8', newline='\n')
        request = dict(self.request, input=str(path), skip_bg=True)
        self.assertEqual(len(engine.pipeline(request)[2]['palette']), 1)

    def test_tissues_deterministic_and_distinct(self):
        values = [self.render(fabric_base=name)[1].digest() for name in fabric.BASES]
        self.assertEqual(len(set(values)), 4)
        self.assertEqual(values[0], self.render(fabric_base='felt_dark')[1].digest())

    def test_materials(self):
        values = [self.render(thread_material=name)[1].digest() for name in materials.PRESETS]
        self.assertEqual(len(set(values)), 4)
        with self.assertRaises(ChevronError):
            materials.apply({}, 'missing')

    def test_fill_modes_and_stitch_length(self):
        values = [self.render(fill_mode=name, max_stitch_len_px=8)[1].digest()
                  for name in ('satin', 'tatami', 'chevron')]
        self.assertEqual(len(set(values)), 3)
        short = self.render(fill_mode='satin', max_stitch_len_px=8)[1].digest()
        long = self.render(fill_mode='satin', max_stitch_len_px=40)[1].digest()
        self.assertNotEqual(short, long)
        turned = self.render(fill_mode='tatami', angle_deg=90)[1].digest()
        straight = self.render(fill_mode='tatami', angle_deg=0)[1].digest()
        self.assertNotEqual(turned, straight)

    def test_auto_selection(self):
        w, h = 30, 12
        labels = bytearray([255] * (w * h))
        for y in range(2, 10):
            for x in range(2, 28):
                labels[y * w + x] = 0
        layout = chevron.describe(w, h)
        self.assertEqual(tatami.prepare(labels, w, h, layout, 40, 'auto'),
                         satin.prepare(labels, w, h, layout, 40))
        self.assertEqual(tatami.prepare(labels, w, h, layout, 8, 'auto'),
                         tatami.prepare(labels, w, h, layout, 8, 'tatami'))


if __name__ == '__main__':
    unittest.main()
