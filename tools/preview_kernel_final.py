"""Нативный лист Phase 19: python -m tools.preview_kernel_final."""
import hashlib
import time
from pathlib import Path

from src.raster import Raster
from src.nodes.encode_png import encode_png
from src.nodes import fill_chevron, fill_tatami, render_fill
from tools.catalog_art import composite, rectangle
from tools.emblem_shapes import W, H, blank, oval, patch
from tools.preview_emblem_variants import native_crop, fabric

REPORTS = Path(__file__).resolve().parent.parent / 'detprof' / 'reports'


def triangle():
    """Тёмные замкнутые острова внутри зелёной вышитой фигуры."""
    mask = blank()
    circles = ((160, 116), (130, 175), (190, 175), (105, 235),
               (160, 235), (215, 235))
    for y in range(28, 308):
        for x in range(W):
            if abs(x - 160) > (y - 28) * .48:
                continue
            black = any((x - cx) ** 2 + (y - cy) ** 2 < 16 ** 2 for cx, cy in circles)
            mask[y * W + x] = 0 if black else 1
    return [(mask, [(21, 21, 24), (22, 145, 89)],
             'short_45', 'macro_relief', 'polyester')]


def sew(labels, colors, mode, preset, material):
    """Физические стежки шириной 5,5 пикселя, без масштабирования."""
    layout = fill_chevron.describe(W, H, thickness=5.5, angle_deg=45)
    layout.update(fill_mode=mode, texture_preset=preset)
    samples = fill_tatami.prepare(labels, W, H, layout, 24, mode, density_px=5.5)
    return render_fill.render(labels, colors, layout, samples=samples, material=material,
                              skip_bg=True, quality='enhanced', shader_style='macro')


def design(layers, textile=False):
    """Замерить подготовку и вышивку одного изображения."""
    start = time.perf_counter()
    base = fabric() if textile else Raster.solid(W, H, (218, 219, 214))
    for args in layers:
        composite(base, sew(*args), 0, 0)
    return base, (time.perf_counter() - start) * 1000


def main():
    sheet = Raster.solid(960, 720, (236, 235, 230))
    timings = []
    variants = ((triangle(), False), (oval()[:2], False), (patch()[:3], True))
    for index, (layers, textile) in enumerate(variants):
        image, elapsed = design(layers, textile)
        timings.append(elapsed)
        composite(sheet, image, index * W, 0)
        rectangle(sheet, index * W + 67, 399, 186, 186, (73, 76, 72))
        composite(sheet, native_crop(image, 70, 80), index * W + 70, 402)
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    target = REPORTS / 'preview_kernel_final.png'
    target.write_bytes(png)
    print('Лист:', target, '960 x 720; фрагменты 180 x 180, масштаб 1:1')
    print('SHA-256:', hashlib.sha256(png).hexdigest())
    for name, elapsed in zip(('ТРЕУГОЛЬНИК', 'ОВАЛ', 'НАШИВКА'), timings):
        print(f'{name}: {elapsed:.3f} мс')


if __name__ == '__main__':
    main()
