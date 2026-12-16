"""Проверка масок букв и настоящих образцов диагностического листа."""
import unittest

from tools.catalog_art import GLYPHS, text_mask
from tools.preview_cyrillic_catalog import NAMES, TITLES, badge_masks, lettering, swatch


class CyrillicCatalogTest(unittest.TestCase):
    def test_all_required_letters(self):
        phrases = ('ВЕЛИКИЙ И МОГУЧИЙ', 'ШЁЛК / ГЛАДЬ / ТАТАМИ',
                   'СФУ • 2026', 'Т Ж Ф Щ', *TITLES)
        for phrase in phrases:
            self.assertEqual(set(phrase) - set(GLYPHS), set())
        for letter in 'ТЖФЩ':
            mask = bytearray([255]) * (40 * 50)
            text_mask(mask, 40, 50, letter, 5, 8, 4, 2)
            self.assertGreater(mask.count(0), 30)

    def test_scene_masks(self):
        masks = badge_masks(490, 310)
        self.assertEqual(len(masks), 4)
        for mask in masks:
            self.assertEqual(len(mask), 490 * 310)
            self.assertIn(0, mask)
            self.assertIn(255, mask)
        self.assertIn(1, masks[-1])
        letters = lettering(490, 310)
        self.assertGreater(letters.count(0), 1000)
        self.assertTrue(all(v in (0, 255) for v in letters))

    def test_four_distinct_swatches(self):
        results = []
        for name in NAMES:
            image, ms = swatch(name)
            self.assertEqual((image.width, image.height), (220, 220))
            self.assertGreater(ms, 0)
            results.append(image.digest())
        self.assertEqual(len(set(results)), 4)


if __name__ == '__main__':
    unittest.main()
