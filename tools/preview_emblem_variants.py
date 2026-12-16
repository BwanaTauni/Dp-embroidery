"""Четыре нашивки с нативными фрагментами: python -m tools.preview_emblem_variants."""
import time
from pathlib import Path

from src.raster import Raster
import src.nodes.fill_chevron as chevron
import src.nodes.fill_tatami as tatami
import src.nodes.render_fill as render_fill
from src.nodes.encode_png import encode_png
from tools.catalog_art import composite, label, rectangle
from tools.emblem_shapes import W, H, shield, oval, geometry, patch

REPORTS = Path(__file__).resolve().parent.parent / 'detprof' / 'reports'
DESIGNS = (('ГЕРБ', shield), ('ОВАЛ', oval), ('ЭМБЛЕМА', geometry), ('НАШИВКА', patch))


def sew(labels, colors, mode, preset, material):
    """Полный путь расчёта: пять пикселей ширины нити, сглаживание 2×2."""
    layout = chevron.describe(W, H, thickness=5.0, angle_deg=45)
    layout.update(fill_mode=mode, texture_preset=preset)
    samples = tatami.prepare(labels, W, H, layout, 24, mode, density_px=5.0)
    return render_fill.render(labels, colors, layout, samples=samples, material=material,
                              skip_bg=True, quality='enhanced', shader_style='macro')


def fabric():
    """Тёмный диагональный твил с базовым цветом #24262b."""
    result = Raster.solid(W, H, (36, 38, 43))
    for y in range(H):
        for x in range(W):
            grain = 3 if (x - y) % 6 in (0, 1) else -1
            idx = (y * W + x) * 3
            for k in range(3):
                result.rgb[idx + k] = max(0, min(255, result.rgb[idx + k] + grain))
    return result


def render_design(design):
    """Одна эмблема, включая построение масок и наложение её слоёв."""
    start = time.perf_counter()
    base = fabric() if design is patch else Raster.solid(W, H, (217, 216, 211))
    for mask, colors, mode, preset, material in design():
        image = sew(mask, colors, mode, preset, material)
        composite(base, image, 0, 0)
    return base, (time.perf_counter() - start) * 1000


def native_crop(image, x, y):
    """Настоящий фрагмент 180×180 без масштабирования и интерполяции."""
    crop = Raster.solid(180, 180, (255, 255, 255))
    for row in range(180):
        src = ((y + row) * image.width + x) * 3
        dst = row * 180 * 3
        crop.rgb[dst:dst + 180 * 3] = image.rgb[src:src + 180 * 3]
    return crop


def make_sheet():
    """Четыре разные эмблемы и неизменённые нативные крупные фрагменты."""
    sheet = Raster.solid(1080, 840, (236, 235, 230))
    timings = {}
    for index, (title, design) in enumerate(DESIGNS):
        x, y = (index % 2) * 540, (index // 2) * 420
        image, timings[title] = render_design(design)
        composite(sheet, image, x + 8, y + 43)
        rectangle(sheet, x + 343, y + 106, 184, 184, (77, 78, 75))
        composite(sheet, native_crop(image, 70, 80), x + 345, y + 108)
        label(sheet, title, x + 14, y + 17, 2.0)
    return sheet, timings


def main():
    sheet, timings = make_sheet()
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    target = REPORTS / 'preview_emblem_variants.png'
    target.write_bytes(png)
    print('Лист:', target, '1080 x 840, изображения и фрагменты 1:1')
    for title, elapsed in timings.items():
        print(f'{title}: {elapsed:.3f} мс')


if __name__ == '__main__':
    main()
