"""Контуры кириллицы и операции для проверочного листа без внешних шрифтов."""
import math

from src.raster import Raster
import src.nodes.fill_chevron as chevron
import src.nodes.fill_tatami as tatami
import src.nodes.render_fill as render_fill

GLYPHS = {
    'А': ('0,7 0,2 2,0 4,2 4,7', '0,4 4,4'),
    'Б': ('4,0 0,0 0,7 3,7 4,6 4,5 3,4 0,4',),
    'Ъ': ('0,0 1,0 1,7 3,7 4,6 4,5 3,4 1,4',),
    'П': ('0,7 0,0 4,0 4,7',),
    'Я': ('4,7 4,0 1,0 0,1 0,3 1,4 4,4', '1,4 0,7'),
    '3': ('0,0 4,0 2,3 4,4 4,6 3,7 0,7',),
    'D': ('0,0 0,7 3,7 4,6 4,1 3,0 0,0',),
    'В': ('0,0 0,7 3,7 4,6 4,5 3,4 0,4', '0,0 3,0 4,1 4,3 3,4'),
    'Г': ('0,7 0,0 4,0',), 'Д': ('0,7 1,7 2,0 4,0 4,7', '0,7 5,7'),
    'Е': ('4,0 0,0 0,7 4,7', '0,3.5 3,3.5'),
    'Ё': ('4,0 0,0 0,7 4,7', '0,3.5 3,3.5', '1,0 1,-1', '3,0 3,-1'),
    'Ж': ('2,0 2,7', '0,0 4,7', '4,0 0,7'),
    'И': ('0,0 0,7 4,0 4,7',), 'Й': ('0,0 0,7 4,0 4,7', '1,-1 3,-1'),
    'К': ('0,0 0,7', '4,0 0,4 4,7'),
    'Л': ('0,7 1,7 2,0 4,0 4,7',), 'М': ('0,7 0,0 2,4 4,0 4,7',),
    'О': ('0,1 1,0 3,0 4,1 4,6 3,7 1,7 0,6 0,1',),
    'Р': ('0,7 0,0 3,0 4,1 4,3 3,4 0,4',),
    'С': ('4,0 1,0 0,1 0,6 1,7 4,7',),
    'Т': ('0,0 4,0', '2,0 2,7'), 'У': ('0,0 2,4 4,0', '2,4 1,7 0,7'),
    'Ф': ('2,0 2,7', '2,1 0,2 0,5 2,6 4,5 4,2 2,1'),
    'Ч': ('0,0 0,3 1,4 4,4', '4,0 4,7'),
    'Ш': ('0,0 0,7 4,7 4,0', '2,0 2,7'),
    'Щ': ('0,0 0,7 4,7 4,0', '2,0 2,7', '4,7 5,7 5,8'),
    'Ь': ('0,0 0,7 3,7 4,6 4,5 3,4 0,4',),
    '2': ('0,1 1,0 3,0 4,1 4,2 0,7 4,7',),
    '0': ('0,1 1,0 3,0 4,1 4,6 3,7 1,7 0,6 0,1',),
    '6': ('4,0 1,0 0,1 0,6 1,7 3,7 4,6 4,5 3,4 0,4',),
    '/': ('0,7 4,0',), '•': ('2,3 2,4',), ' ': (),
}


def _segment(mask, w, h, a, b, radius):
    """Добавить толстый отрезок в маску ограничивающим прямоугольником."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    for y in range(max(0, int(min(ay, by) - radius - 1)),
                   min(h, int(max(ay, by) + radius + 2))):
        for x in range(max(0, int(min(ax, bx) - radius - 1)),
                       min(w, int(max(ax, bx) + radius + 2))):
            t = max(0.0, min(1.0, ((x + .5 - ax) * dx + (y + .5 - ay) * dy)
                                 / denom)) if denom else 0.0
            if (x + .5 - ax - t * dx) ** 2 + (y + .5 - ay - t * dy) ** 2 <= radius ** 2:
                mask[y * w + x] = 0


def text_mask(mask, w, h, text, x, y, scale, thickness):
    """Векторные штрихи букв; неизвестные знаки считаются ошибкой."""
    for char in text:
        for stroke in GLYPHS[char]:
            points = [tuple(float(v) for v in p.split(',')) for p in stroke.split()]
            for a, b in zip(points, points[1:]):
                aa = (x + scale * a[0], y + scale * a[1])
                bb = (x + scale * b[0], y + scale * b[1])
                _segment(mask, w, h, aa, bb, thickness / 2)
        x += scale * 6


def sew(labels, w, h, colors, mode, preset, angle=45, width=3.5):
    """Действительные узлы заполнения и рендеринга, без замены нитей палитрой."""
    layout = chevron.describe(w, h, thickness=width, angle_deg=angle)
    layout['texture_preset'] = preset
    layout['fill_mode'] = mode
    samples = tatami.prepare(labels, w, h, layout, 18, mode, density_px=width)
    return render_fill.render(labels, colors, layout, samples=samples, material='rayon',
                              skip_bg=True, quality='enhanced', shader_style='macro')


def composite(base, image, x, y):
    """Наложение прозрачной вышивки на непрозрачный лист."""
    for yy in range(image.height):
        for xx in range(image.width):
            i = yy * image.width + xx
            a = 255 if image.alpha is None else image.alpha[i]
            if not a:
                continue
            src, dst = i * 3, ((y + yy) * base.width + x + xx) * 3
            for k in range(3):
                base.rgb[dst + k] = (image.rgb[src + k] * a + base.rgb[dst + k] * (255 - a)
                                     + 127) // 255


def scale_crop(image, x, y, w, h, factor):
    """Целочисленное увеличение без интерполяции и потери отдельных пикселей."""
    out = Raster.solid(w * factor, h * factor, (255, 255, 255))
    for yy in range(out.height):
        for xx in range(out.width):
            src = ((y + yy // factor) * image.width + x + xx // factor) * 3
            dst = (yy * out.width + xx) * 3
            out.rgb[dst:dst + 3] = image.rgb[src:src + 3]
    return out


def rectangle(sheet, x, y, w, h, color):
    """Непрозрачная прямоугольная подложка."""
    line = bytes(color) * w
    for yy in range(y, y + h):
        off = (yy * sheet.width + x) * 3
        sheet.rgb[off:off + len(line)] = line


def label(sheet, text, x, y, size=2, color=(38, 42, 43)):
    """Заголовок теми же векторными буквами, что и проверочная надпись."""
    mask = bytearray([255]) * (sheet.width * sheet.height)
    text_mask(mask, sheet.width, sheet.height, text, x, y, size, max(1, size * .35))
    for i, value in enumerate(mask):
        if value == 0:
            sheet.rgb[i * 3:i * 3 + 3] = bytes(color)
