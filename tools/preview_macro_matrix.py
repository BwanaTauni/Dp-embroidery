"""Матрица нативных вышитых образцов: python -m tools.preview_macro_matrix."""
import time
from pathlib import Path

from src.raster import Raster
import src.nodes.fill_chevron as chevron
import src.nodes.fill_tatami as tatami
import src.nodes.render_fill as render_fill
from src.nodes.encode_png import encode_png
from tools.catalog_art import GLYPHS, composite, label, text_mask

REPORTS = Path(__file__).resolve().parent.parent / 'detprof' / 'reports'
MODES = ('satin', 'tatami', 'short_45', 'auto')
MODE_TITLES = ('ГЛАДЬ', 'ТАТАМИ', 'КОРОТКИЙ 45', 'АВТО')
PRESETS = ('silky', 'plush', 'heavy', 'macro_relief')
PRESET_TITLES = ('ШЁЛК', 'ОБЪЁМ 3D', 'ПРЯЖА', 'РЕЛЬЕФ')
MATERIALS = ('polyester', 'rayon', 'cotton', 'metallic')
MATERIAL_TITLES = ('ПОЛИЭСТЕР', 'ВИСКОЗА', 'ХЛОПОК', 'МЕТАЛЛИК')
GLYPHS.update({
    'З': ('0,0 3,0 4,1 4,3 2,3.5 4,4 4,6 3,7 0,7',),
    'Х': ('0,0 4,7', '4,0 0,7'),
    'Э': ('0,0 3,0 4,1 4,6 3,7 0,7', '1,3.5 4,3.5'),
    '4': ('0,0 0,4 4,4', '4,0 4,7'),
    '5': ('4,0 0,0 0,3 3,3 4,4 4,6 3,7 0,7',),
})


def sew(mask, w, h, colors, mode, preset, material):
    """Полный путь узлов при ширине нити ровно 6 пикселей."""
    layout = chevron.describe(w, h, thickness=6.0, angle_deg=45)
    layout.update(fill_mode=mode, texture_preset=preset)
    samples = tatami.prepare(mask, w, h, layout, 28.8, mode, density_px=6.0)
    return render_fill.render(mask, colors, layout, samples=samples, material=material,
                              skip_bg=True, quality='enhanced', shader_style='macro')


def phi_mask():
    """Фигура Ф шириной штриха 24 пикселя, на прозрачной подложке."""
    w, h = 220, 118
    mask = bytearray([255]) * w * h
    text_mask(mask, w, h, 'Ф', 82, 12, 13, 24)
    return mask


def split_mask():
    """Два соседних участка с разделением по диагонали."""
    w, h = 220, 118
    mask = bytearray([255]) * (w * h)
    for y in range(3, h - 3):
        for x in range(3, w - 3):
            mask[y * w + x] = 0 if x * h + y * w < w * h else 1
    return mask


def timed(mask, w, h, colors, mode, preset, material):
    """Время расчёта узлов без рисования подписей и сборки листа."""
    started = time.perf_counter()
    image = sew(mask, w, h, colors, mode, preset, material)
    return image, (time.perf_counter() - started) * 1000


def matrix_row(sheet, y, titles, values, category, timings):
    """Четыре отдельных нативных кадра; изображение не увеличивается."""
    mask = phi_mask() if category == 'mode' else split_mask()
    colors = [(226, 182, 89)] if category == 'mode' else [(21, 21, 24), (25, 154, 99)]
    for index, value in enumerate(values):
        mode = value if category == 'mode' else 'short_45'
        preset = value if category == 'preset' else 'silky'
        material = value if category == 'material' else 'rayon'
        image, elapsed = timed(mask, 220, 118, colors, mode, preset, material)
        timings[f'{category}:{value}'] = elapsed
        x = 10 + 240 * index
        composite(sheet, image, x, y + 20)
        label(sheet, titles[index], x + 3, y + 3, 1.6, (30, 32, 31))


def bold_mask():
    """Две строки крупной кириллицы со штрихом 24 пикселя."""
    w, h = 940, 165
    mask = bytearray([255]) * (w * h)
    x = 20
    for char in 'ВЕЛИКИЙ И МОГУЧИЙ':
        text_mask(mask, w, h, char, x, 15, 7.5, 24)
        x += 20 if char == ' ' else 57
    x = 275
    for char in 'ЖФЩЭ':
        text_mask(mask, w, h, char, x, 88, 8.5, 24)
        x += 110
    return mask


def make_sheet():
    """Три ряда сравнений и полноразмерная строка глади."""
    sheet = Raster.solid(960, 720, (122, 122, 122))
    durations = {}
    matrix_row(sheet, 5, MODE_TITLES, MODES, 'mode', durations)
    matrix_row(sheet, 156, PRESET_TITLES, PRESETS, 'preset', durations)
    matrix_row(sheet, 307, MATERIAL_TITLES, MATERIALS, 'material', durations)
    mask = bold_mask()
    strip, durations['strip'] = timed(mask, 940, 165, [(224, 185, 97)],
                                      'satin', 'silky', 'rayon')
    composite(sheet, strip, 10, 543)
    label(sheet, 'ВЕЛИКИЙ И МОГУЧИЙ / Ж Ф Щ Э', 14, 517, 1.6, (30, 32, 31))
    return sheet, durations


def main():
    sheet, durations = make_sheet()
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    path = REPORTS / 'preview_macro_matrix.png'
    path.write_bytes(png)
    print('Лист:', path, '960 x 720, масштаб 1:1')
    for name, elapsed in durations.items():
        print(f'{name}: {elapsed:.3f} мс')


if __name__ == '__main__':
    main()
