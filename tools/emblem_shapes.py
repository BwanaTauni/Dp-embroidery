"""Векторные маски четырёх оригинальных эмблем без внешних ресурсов."""
import math
import xml.etree.ElementTree as ET

from tools.catalog_art import GLYPHS, _segment, text_mask

W, H = 320, 340
BG = 255
GLYPHS.update({
    'Н': ('0,0 0,7', '4,0 4,7', '0,3.5 4,3.5'),
    'Э': ('0,0 3,0 4,1 4,6 3,7 0,7', '1,3.5 4,3.5'),
    'Ы': ('0,0 0,7 2,7 3,6 3,5 2,4 0,4', '4,0 4,7'),
})
OVAL_SVG = '''<svg width="320" height="340" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="grad" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#07123d"/><stop offset="1" stop-color="#1b61c7"/>
</linearGradient></defs><ellipse cx="160" cy="170" rx="142" ry="99" fill="url(#grad)"/>
</svg>'''


def blank():
    return bytearray([BG]) * (W * H)


def text_layer(text, x, y, scale, weight, serif=False):
    """Текст задан собственными контурами; засечки добавляются к опорным штрихам."""
    mask = blank()
    text_mask(mask, W, H, text, x, y, scale, weight)
    if serif:
        for i, char in enumerate(text):
            if char != ' ':
                xx = x + i * scale * 6
                _segment(mask, W, H, (xx - 1, y + 7 * scale),
                         (xx + 2, y + 7 * scale), 1)
    return mask


def shield():
    """Щит с гербовыми четвертями, разделителями и золотым шевроном."""
    mask = blank()
    for y in range(28, 310):
        for x in range(W):
            dy = max(0, y - 178)
            half = max(0, 135 * (1 - (dy / 132) ** 1.35))
            dx = abs(x - 160)
            if dx >= half:
                continue
            index = y * W + x
            if dx > half - 7 or y < 35:
                color = 0
            elif y < 88:
                color = 0
            elif abs(x - 160) < 4 or abs(y - 184) < 4:
                color = 1
            elif (x < 160) == (y < 184):
                color = 2 if (y // 15) % 2 else 1
            else:
                color = 0 if (y // 18) % 2 else 2
            if 114 < x < 206 and 144 < y < 228 and abs(x - 160) + abs(y - 186) < 52:
                color = 0 if abs(x - 160) + abs(y - 186) < 45 else 1
                if abs(x - 160) < 9 or abs(y - 183) < 7:
                    color = 1
            mask[index] = color
    ink = text_layer('ШЕВРОН', 92, 48, 3.8, 3.2, serif=True)
    return [(mask, [(210, 163, 62), (24, 23, 26), (154, 28, 37)], 'auto', 'silky', 'rayon'),
            (ink, [(27, 23, 24)], 'auto', 'silky', 'rayon')]


def gradient_colors():
    """Прочитать два цвета SVG-градиента и приблизить их восемью нитями."""
    root = ET.fromstring(OVAL_SVG)
    stops = [el.get('stop-color') for el in root.iter() if el.tag.endswith('stop')]
    colors = [tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) for color in stops]
    return [tuple(round(colors[0][k] * (1 - i / 7) + colors[1][k] * i / 7)
                  for k in range(3)) for i in range(8)]


def oval():
    """Овал с настоящей ссылкой SVG на градиент, дискретизированный нитями."""
    field, ring, script = blank(), blank(), blank()
    for y in range(H):
        for x in range(W):
            radius = ((x - 160) / 142) ** 2 + ((y - 170) / 99) ** 2
            idx = y * W + x
            if radius < .90:
                field[idx] = min(7, max(0, int(((x - 20) + (y - 70)) / 420 * 8)))
            if .89 <= radius <= 1.0 or .77 <= radius <= .81:
                ring[idx] = 0
    calligraphy(script)
    return [(field, gradient_colors(), 'auto', 'plush', 'rayon'),
            (ring, [(204, 214, 222)], 'auto', 'plush', 'metallic'),
            (script, [(237, 240, 230)], 'auto', 'plush', 'rayon')]


def calligraphy(mask):
    """Связная наклонная рукописная линия с петлями и подчеркиванием."""
    strokes = [
        [(60, 196), (70, 163), (84, 148), (98, 147), (88, 163), (72, 172), (99, 172)],
        [(96, 172), (91, 186), (94, 194), (105, 193), (114, 180), (111, 174), (102, 176)],
        [(114, 180), (124, 174), (119, 194), (130, 177), (140, 175), (133, 194)],
        [(141, 181), (154, 174), (161, 177), (155, 192), (146, 195), (140, 190), (141, 181)],
        [(162, 180), (174, 173), (167, 194), (181, 177), (190, 175), (184, 194)],
        [(192, 182), (205, 174), (212, 177), (205, 191), (195, 194), (190, 189), (192, 182)],
        [(50, 214), (88, 207), (132, 204), (181, 202), (234, 198), (260, 190)],
    ]
    for stroke in strokes:
        for a, b in zip(stroke, stroke[1:]):
            _segment(mask, W, H, a, b, 3.0)


def geometry():
    """Контрастная треугольная эмблема с вырезами и центральным глазом."""
    mask, eye = blank(), blank()
    for y in range(30, 298):
        half = (y - 30) * .48
        for x in range(W):
            if abs(x - 160) > half:
                continue
            i = y * W + x
            dx, dy = x - 160, y - 168
            wave = math.sin(x * .12 + math.sin(y * .048) * 2.3) + math.cos(y * .14 + x * .035)
            rim = half - abs(dx) < 5 or y > 290
            color = 0 if wave > .45 else 1
            if rim:
                color = 1
            lens = abs(dx) / 75 + abs(dy) / 30
            if lens < 1:
                color = 0 if dx * dx + dy * dy < 19 ** 2 or lens > .77 else 1
            mask[i] = color
            if lens < .08 or ((dx + 6) ** 2 + (dy + 6) ** 2 < 25):
                eye[i] = 0
    return [(mask, [(20, 20, 20), (27, 151, 97)], 'short_45', 'macro_relief', 'polyester'),
            (eye, [(197, 224, 185)], 'short_45', 'macro_relief', 'polyester')]


def _patch_inside(x, y, margin):
    """Закруглённый контур военной нашивки."""
    dx = max(abs(x - 160) - (115 - margin), 0)
    dy = max(abs(y - 170) - (110 - margin), 0)
    return dx * dx + dy * dy <= (25 - margin) ** 2


def patch():
    """Тёмный твил, матовый фон и широкий гладьевой бортик."""
    field, border, words, mark = blank(), blank(), blank(), blank()
    for y in range(H):
        for x in range(W):
            if _patch_inside(x, y, 0):
                i = y * W + x
                if _patch_inside(x, y, 15):
                    field[i] = 0
                else:
                    border[i] = 0
                if (x - 160) ** 2 + (y - 191) ** 2 < 55 ** 2:
                    mark[i] = 0 if abs(x - 160) < 8 or abs(y - 191) < 8 else 1
    arc_text(words, 'СЛУЖБА • СФУ', 3.2)
    return [(field, [(66, 77, 52)], 'tatami', 'heavy', 'cotton'),
            (border, [(159, 155, 113)], 'satin', 'heavy', 'cotton'),
            (mark, [(216, 203, 148), (35, 39, 34)], 'tatami', 'heavy', 'cotton'),
            (words, [(221, 210, 165)], 'satin', 'heavy', 'cotton')]


def arc_text(mask, text, scale):
    """Буквы на дуге без изменения размеров самих стежков."""
    start = 160 - len(text) * scale * 3
    for i, ch in enumerate(text):
        x = start + i * scale * 6
        y = 74 + .0018 * (x - 160) ** 2
        text_mask(mask, W, H, ch, x, y, scale, 3.5)
