"""Проверки новых настроек и совместимости с закреплёнными примерами."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import src.app as app
import src.engine as engine
import src.params as params
from src.errors import ChevronError

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / 'fixtures' / 'golden' / '_e2e'


class Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class Palette:
    def get_overrides(self):
        return {0: '#FFFFFF'}


class StitchControlsTest(unittest.TestCase):
    def setUp(self):
        self.request = {'version': 1, 'input': str(EXAMPLES / '04_ppm_p6' / 'input.ppm'),
                        'width': 32, 'height': 32, 'colors': 1}

    def test_boundaries_and_invalid_values(self):
        for key, values in (('thickness_px', (1.5, 8)), ('angle_deg', (0, 180))):
            for value in values:
                params.validate_request(dict(self.request, **{key: value}))
        for key, values in (('thickness_px', (1.4, 8.1, True, float('nan'))),
                            ('angle_deg', (-1, 181, True, float('nan')))):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ChevronError):
                    params.validate_request(dict(self.request, **{key: value}))

    def test_controls_change_stitches(self):
        baseline = engine.pipeline(self.request)[1].digest()
        same = dict(self.request, thickness_px=3, angle_deg=0)
        self.assertEqual(engine.pipeline(same)[1].digest(), baseline)
        variations = ({'thickness_px': 5}, {'angle_deg': 90},
                      {'stitch': {'style': {'sheen': 0.8}}},
                      {'stitch': {'style': {'puncture_k': 0.9}}})
        for change in variations:
            with self.subTest(change=change):
                self.assertNotEqual(engine.pipeline(dict(self.request, **change))[1].digest(),
                                    baseline)

    def test_gui_request_without_display(self):
        obj = app.Application.__new__(app.Application)
        obj.input_path = self.request['input']
        obj.width, obj.height, obj.colors = Value('32'), Value('32'), Value(1)
        obj.thickness, obj.angle = Value(6), Value(45)
        obj.sheen, obj.puncture, obj.palette = Value(.8), Value(.7), Palette()
        req = params.validate_request(obj._request())
        self.assertEqual((req['thickness_px'], req['angle_deg']), (6, 45))
        self.assertEqual((req['style']['sheen'], req['style']['puncture_k']), (.8, .7))
        self.assertEqual(req['overrides'][0]['label'], 0)

    def test_seven_existing_examples(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            for folder in sorted(EXAMPLES.glob('0*')):
                with self.subTest(example=folder.name):
                    self._check_example(folder, Path(temp))

    def _check_example(self, folder, temp):
        request = json.loads((folder / 'request.json').read_text(encoding='utf-8'))
        expected = json.loads((folder / 'expected.json').read_text(encoding='utf-8'))
        request['input'] = str(folder / request['input'])
        request['output'] = str(temp / folder.name)
        actual = engine.render_request(request)
        actual['output'] = 'out'
        self.assertEqual(actual, expected['result'])
        for name in ('before', 'after'):
            data = (temp / folder.name / f'{name}.png').read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected[name + '_sha256'])


if __name__ == '__main__':
    unittest.main()
