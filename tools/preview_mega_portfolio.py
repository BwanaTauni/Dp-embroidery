"""Девять сюжетов после склейки глади: python -m tools.preview_mega_portfolio."""
import hashlib
import time
from pathlib import Path

from src.raster import Raster
from src.nodes import fill_chevron, fill_tatami, render_fill
from src.nodes.encode_png import encode_png
from tools.catalog_art import composite, text_mask, _segment
from tools.portfolio_shapes import (W, H, blank, layer, crest, sunset, stealth, compass,
                                    workwear, macro)
from tools.portfolio_type import monogram


def type_scene():
    """Две читаемые строки кириллицы на одной ткани."""
    mask = blank()
    for i, char in enumerate('СИБИРЬ •'):
        x = 47 + i * 39
        text_mask(mask, W, H, char, x, 68 + .001 * (x - 185) ** 2, 6.4, 12)
    text_mask(mask, W, H, 'КРАСНОЯРСК', 30, 190, 5.9, 10)
    return (229, 225, 208), [layer(mask, [(34, 49, 86)], 'satin', 'silky', 'rayon')]


CURSIVE = {
    'C': ('4,0 1,0 0,1 0,6 1,7 4,7',),
    'u': ('0,3 0,6 1,7 3,7 4,6 4,3',),
    's': ('4,3 1,3 0,4 1,5 3,5 4,6 3,7 0,7',),
    't': ('2,0 2,6 3,7 4,7', '0,3 4,3'),
    'o': ('1,3 0,4 0,6 1,7 3,7 4,6 4,4 3,3 1,3',),
    'm': ('0,7 0,3 2,3 2,7', '2,3 4,3 4,7'),
    'S': ('4,0 1,0 0,1 0,2 1,3 3,4 4,5 4,6 3,7 0,7',),
    'i': ('2,3 2,7', '2,0 2,1'),
    'c': ('4,3 1,3 0,4 0,6 1,7 4,7',),
    'h': ('0,0 0,7', '0,4 1,3 3,3 4,4 4,7'),
}


def script_word(mask, text, x, y, scale):
    """Связать наклонённые буквы общей линией у основания."""
    for i, char in enumerate(text):
        origin = x + i * scale * 6
        for stroke in CURSIVE[char]:
            points = [tuple(float(v) for v in pair.split(',')) for pair in stroke.split()]
            for a, b in zip(points, points[1:]):
                aa = (origin + scale * (a[0] + (7 - a[1]) * .25), y + scale * a[1])
                bb = (origin + scale * (b[0] + (7 - b[1]) * .25), y + scale * b[1])
                _segment(mask, W, H, aa, bb, 4.5)
        if i < len(text) - 1:
            _segment(mask, W, H, (origin + 4 * scale, y + 7 * scale),
                     (origin + 6 * scale, y + 7 * scale), 3.5)


def script_scene():
    mask = blank()
    script_word(mask, 'Custom', 48, 66, 8.0)
    script_word(mask, 'Stitch', 60, 184, 8.0)
    _segment(mask, W, H, (45, 260), (355, 239), 5)
    return (231, 225, 216), [layer(mask, [(50, 73, 100)], 'satin', 'silky', 'rayon')]


REPORTS = Path(__file__).resolve().parent.parent / 'detprof' / 'reports'
SCENES = (('ГЕРБ', crest), ('ЗАКАТ', sunset), ('ТАКТИЧЕСКАЯ', stealth),
          ('КИРИЛЛИЦА', type_scene), ('ПОДПИСЬ', script_scene), ('КОМПАС', compass),
          ('РАБОЧАЯ', workwear), ('МОНОГРАММА', monogram), ('МАКРО 300%', macro))


def cloth(color, texture):
    """Натуральная пиксельная подложка: твил, холст или мягкий бархат."""
    result = Raster.solid(W, H, color)
    for y in range(H):
        for x in range(W):
            if texture == 2:
                delta = 3 if (x - y) % 7 < 2 else -1
            elif texture == 6:
                delta = (2 if x % 4 == 0 else 0) + (2 if y % 4 == 0 else -1)
            elif texture == 7:
                delta = ((x * 17 + y * 31 + x * y) % 5) - 2
            else:
                continue
            i = (y * W + x) * 3
            for k in range(3):
                result.rgb[i + k] = max(0, min(255, color[k] + delta))
    return result


def sew(args):
    """Каждый слой вычисляется исходным движком в размере выходного пикселя."""
    mask, colors, mode, preset, material, angle, width = args
    layout = fill_chevron.describe(W, H, thickness=width, angle_deg=angle)
    layout.update(fill_mode=mode, texture_preset=preset)
    samples = fill_tatami.prepare(mask, W, H, layout, 24, mode, density_px=width)
    return render_fill.render(mask, colors, layout, samples=samples, material=material,
                              skip_bg=True, quality='enhanced', shader_style='macro')


def render_scene(index, design):
    """Замерить построение геометрии, ткани и всех слоёв вышивки."""
    start = time.perf_counter()
    background, layers = design()
    image = cloth(background, index)
    for item in layers:
        composite(image, sew(item), 0, 0)
    return image, (time.perf_counter() - start) * 1000


def main():
    sheet = Raster.solid(W * 3, H * 3, (232, 230, 225))
    timings = []
    for index, (title, design) in enumerate(SCENES):
        image, elapsed = render_scene(index, design)
        composite(sheet, image, index % 3 * W, index // 3 * H)
        timings.append((title, elapsed))
        print(f'{index + 1}. {title}: {elapsed:.3f} мс', flush=True)
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    target = REPORTS / 'preview_portfolio_v2.png'
    target.write_bytes(png)
    print('Лист:', target, '1260 x 960, масштаб 1:1; макронить построена шире в 3 раза')
    print('SHA-256:', hashlib.sha256(png).hexdigest())


if __name__ == '__main__':
    main()
