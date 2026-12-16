"""Диагностический лист: python -m tools.preview_cyrillic_catalog."""
import math
import time
from pathlib import Path

from src.raster import Raster
from src.nodes.encode_png import encode_png
from tools.catalog_art import composite, label, rectangle, scale_crop, sew, text_mask

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / 'detprof' / 'reports'
NAMES = ('silky', 'plush', 'heavy', 'macro_relief')
TITLES = ('ШЁЛК', 'ОБЪЁМ 3D', 'ПРЯЖА', 'РЕЛЬЕФ')


def swatch(name):
    """Маска образца: диагональная граница двух реально заданных цветов."""
    side = 74
    labels = bytearray([255]) * side * side
    for y in range(2, 72):
        for x in range(2, 72):
            labels[y * side + x] = 0 if x + y < 74 else 1
    start = time.perf_counter()
    image = sew(labels, side, side, [(20, 20, 20), (22, 145, 90)], 'short_45', name)
    elapsed = (time.perf_counter() - start) * 1000
    base = Raster.solid(side, side, (122, 122, 122))
    composite(base, image, 0, 0)
    scaled = scale_crop(base, 0, 0, 74, 74, 3)
    return scale_crop(scaled, 1, 1, 220, 220, 1), elapsed


def _rounded(x, y):
    """Скруглённый прямоугольник для формы нашивки."""
    dx = max(abs(x - 245) - 202, 0)
    dy = max(abs(y - 155) - 112, 0)
    return dx * dx + dy * dy <= 30 * 30


def badge_masks(w, h):
    """Независимые маски широкого поля, контура, ленты и эмблемы."""
    field = bytearray([255]) * w * h
    border, ribbon, emblem = (bytearray(field) for _ in range(3))
    for y in range(h):
        for x in range(w):
            i = y * w + x
            if not _rounded(x, y):
                continue
            field[i] = 0
            if any(not _rounded(x + dx, y + dy) for dx, dy in ((5, 0), (-5, 0), (0, 5), (0, -5))):
                border[i] = 0
            curve = 220 + 18 * math.sin((x - 40) * math.pi / 410)
            if 50 <= x <= 440 and abs(y - curve) < 12:
                ribbon[i] = 0
            if (x - 405) ** 2 + (y - 145) ** 2 < 28 ** 2:
                emblem[i] = 0 if x + y < 550 else 1
    return field, border, ribbon, emblem


def lettering(w, h):
    """Три строки кириллицы и отдельные соединения Т, Ж, Ф, Щ."""
    mask = bytearray([255]) * w * h
    for text, x, y, scale, weight in (
        ('ВЕЛИКИЙ И МОГУЧИЙ', 52, 62, 3.6, 2.4),
        ('ШЁЛК / ГЛАДЬ / ТАТАМИ', 48, 104, 3.0, 2.0),
        ('СФУ • 2026', 50, 145, 3.0, 2.8),
        ('Т Ж Ф Щ', 255, 153, 3.0, 2.4)):
        text_mask(mask, w, h, text, x, y, scale, weight)
    return mask


def badge():
    """Настоящие разные заливки объединяются слоями в одну нашивку."""
    w, h = 490, 310
    field, border, ribbon, emblem = badge_masks(w, h)
    base = Raster.solid(w, h, (225, 225, 222))
    layers = ((field, [(19, 50, 38)], 'tatami', 'silky', 38, 3.5),
              (ribbon, [(217, 168, 67)], 'satin', 'plush', 15, 4.0),
              (emblem, [(20, 20, 20), (41, 165, 109)], 'short_45', 'macro_relief', 45, 3.0),
              (lettering(w, h), [(238, 224, 185)], 'auto', 'silky', 50, 2.5),
              (border, [(197, 156, 65)], 'satin', 'plush', 30, 3.0))
    for mask, colors, mode, preset, angle, width in layers:
        image = sew(mask, w, h, colors, mode, preset, angle, width)
        composite(base, image, 0, 0)
    return base


def make_sheet():
    """Сверху четыре увеличенных образца, снизу нашивка и увеличенный текст."""
    sheet = Raster.solid(1000, 740, (238, 237, 233))
    durations = {}
    for i, name in enumerate(NAMES):
        x = 20 + 245 * i
        rectangle(sheet, x + 5, 57, 220, 220, (151, 150, 146))
        image, durations[name] = swatch(name)
        composite(sheet, image, x, 52)
        label(sheet, TITLES[i], x + 4, 23, 2)
    image = badge()
    composite(sheet, image, 10, 350)
    composite(sheet, scale_crop(image, 240, 132, 150, 100, 3), 530, 350)
    label(sheet, 'ВЕЛИКИЙ И МОГУЧИЙ', 15, 312, 2)
    label(sheet, 'Т Ж Ф Щ', 535, 312, 2)
    return sheet, durations


def main():
    sheet, durations = make_sheet()
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    target = REPORTS / 'preview_cyrillic_catalog.png'
    target.write_bytes(png)
    print('Лист:', target)
    for name in NAMES:
        print(f'{name}: {durations[name]:.3f} мс')


if __name__ == '__main__':
    main()
