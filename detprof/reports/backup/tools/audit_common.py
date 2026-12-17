"""Общие операции трёх листов аудита для текущего варианта движка."""
import json
import math
import subprocess
import time
from array import array
from pathlib import Path

from src.raster import Raster
from src.nodes import fill_chevron, fill_tatami, render_fill
from src.nodes.encode_png import encode_png
from src.nodes.layer_shadow import cast
from tools.catalog_art import composite, _segment, text_mask

SIZE = 900
ROOT = Path(__file__).resolve().parent.parent


def blank(w=SIZE, h=SIZE):
    return bytearray([255]) * (w * h)


def cloth(color, w=SIZE, h=SIZE):
    """Непрозрачная диагональная ткань в точных размерах листа."""
    image = Raster.solid(w, h, color)
    image.receiver_height = array('f', [0]) * (w*h)
    for y in range(h):
        for x in range(w):
            v = 2 if (x - y) % 7 < 2 else -1
            i = (y * w + x) * 3
            for k in range(3):
                image.rgb[i + k] = max(0, min(255, color[k] + v))
    return image


def paint(image, mask, colors, mode='tatami', preset='silky', material='rayon', width=4.2,
          angle=45):
    """Вышить слой в натуральном размере; обводку внутренних областей не добавлять."""
    w, h = image.width, image.height
    bounds = [i for i, value in enumerate(mask) if value != 255]
    if not bounds:
        return
    xs, ys = [i % w for i in bounds], [i // w for i in bounds]
    elevation = 3.2 if mode == 'satin' else 1.2
    pad = math.ceil(3*elevation+3)
    x0, x1 = max(0, min(xs)-pad), min(w, max(xs)+pad+1)
    y0, y1 = max(0, min(ys)-pad), min(h, max(ys)+pad+1)
    sw, sh = x1-x0, y1-y0
    part = bytearray(value for y in range(y0, y1) for value in mask[y*w+x0:y*w+x1])
    layout = fill_chevron.describe(sw, sh, thickness=width, angle_deg=angle)
    layout.update(fill_mode=mode, texture_preset=preset)
    samples = fill_tatami.prepare(part, sw, sh, layout, 24, mode, density_px=width)
    old = render_fill.contour
    try:
        render_fill.contour = lambda *args: None
        stitch = render_fill.render(part, colors, layout, samples=samples, material=material,
                                    skip_bg=True, quality='enhanced', shader_style='macro')
    finally:
        render_fill.contour = old
    cast(image, stitch, image.receiver_height, elevation, x0, y0)
    composite(image, stitch, x0, y0)


def crop(image, x, y, side=220):
    """Фрагмент без увеличения и без интерполяции."""
    out = Raster.solid(side, side, (255, 255, 255))
    for row in range(side):
        i = ((y + row) * image.width + x) * 3
        out.rgb[row * side * 3:(row + 1) * side * 3] = image.rgb[i:i + side * 3]
    return out


def save(image, name, start):
    """Записать конечный лист; существующие листы текущей серии сохраняются."""
    png = encode_png(image)
    branch = subprocess.run(['git', 'branch', '--show-current'], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()
    mapping = json.loads((ROOT/'.detprof'/'session_relay.json').read_text(encoding='utf-8'))
    session = mapping[branch]
    target = ROOT/'docs'/'relay'/session/'artifacts'/name
    if target.parent.resolve().parent.parent != (ROOT/'docs'/'relay').resolve():
        raise ValueError('Недопустимый путь артефакта')
    target.write_bytes(png)
    print(f'{target.name}: {(time.perf_counter()-start)*1000:.3f} мс', flush=True)
