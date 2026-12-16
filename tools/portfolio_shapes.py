"""Геометрические маски портфолио: каждый слой задаётся в натуральных пикселях."""
import math
import xml.etree.ElementTree as ET

W, H, BG = 420, 320, 255
SUNSET_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="320">
<defs><linearGradient id="grad"><stop offset="0" stop-color="#e5614a"/>
<stop offset="0.35" stop-color="#e9ad64"/><stop offset="0.65" stop-color="#be7c91"/>
<stop offset="1" stop-color="#405c98"/></linearGradient></defs>
<ellipse cx="210" cy="160" rx="170" ry="116" fill="url(#grad)"/></svg>'''


def blank():
    return bytearray([BG]) * (W * H)


def layer(mask, colors, mode='tatami', preset='silky', material='rayon', angle=45, width=5):
    return (mask, colors, mode, preset, material, angle, width)


def inside(x, y, points):
    """Чётно-нечётная проверка точки в многоугольнике."""
    result = False
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            result = not result
    return result


def crest():
    mask = blank()
    crown = [(145, 43), (165, 99), (255, 99), (275, 43), (243, 65),
             (210, 27), (177, 65)]
    shield = [(106, 105), (314, 105), (304, 210), (270, 252), (210, 287),
              (150, 252), (116, 210)]
    for y in range(24, 290):
        for x in range(100, 320):
            if inside(x, y, crown):
                mask[y * W + x] = 0
            elif inside(x, y, shield):
                edge = (x < 119 or x > 301 or y < 116 or
                        (y > 205 and abs(x - 210) > (287 - y) * 1.18))
                div = abs(x - 210) < 5 or abs(y - 175) < 5
                mask[y * W + x] = 0 if edge or div else 1 + ((x < 210) != (y < 175))
    return (237, 231, 213), [layer(mask, [(209, 166, 69), (146, 28, 44), (27, 43, 82)],
                                   'auto', 'silky', 'rayon')]


def gradient_colors():
    """Равномерная разбивка настоящих остановок SVG на цвета нитей."""
    root = ET.fromstring(SUNSET_SVG)
    stops = []
    for node in root.iter():
        if node.tag.endswith('stop'):
            s = node.attrib['stop-color']
            stops.append((float(node.attrib['offset']), tuple(int(s[i:i + 2], 16)
                                                              for i in (1, 3, 5))))
    colors = []
    for i in range(24):
        t = i / 23
        a, b = next((a, b) for a, b in zip(stops, stops[1:]) if a[0] <= t <= b[0])
        q = (t - a[0]) / (b[0] - a[0])
        colors.append(tuple(round(a[1][k] * (1 - q) + b[1][k] * q) for k in range(3)))
    return colors


def sunset():
    field, ring = blank(), blank()
    for y in range(35, 285):
        for x in range(30, 390):
            d = ((x - 210) / 170) ** 2 + ((y - 160) / 116) ** 2
            if d < .92:
                field[y * W + x] = max(0, min(23, int((x - 45) / 330 * 24)))
            elif d <= 1:
                ring[y * W + x] = 0
    return (231, 228, 225), [layer(field, gradient_colors(), 'tatami', 'plush'),
                              layer(ring, [(207, 220, 231)], 'satin', 'plush', 'metallic')]


def stealth():
    base, rim, symbol = blank(), blank(), blank()
    for y in range(38, 282):
        for x in range(70, 350):
            dx, dy = abs(x - 210), abs(y - 160)
            d = max(dx / 140, dy / 120, (dx + dy) / 218)
            if d < .90:
                base[y * W + x] = 0
            elif d <= 1:
                rim[y * W + x] = 0
            if ((abs(dx - dy * .8) < 11 and dy < 65) or
                    (dy < 9 and dx < 80) or (dx < 10 and dy < 62)):
                symbol[y * W + x] = 0
    return (34, 36, 40), [layer(base, [(20, 20, 22)], 'tatami', 'macro_relief',
                                'polyester', 45),
                           layer(symbol, [(31, 31, 34)], 'tatami', 'macro_relief',
                                 'polyester', 135),
                           layer(rim, [(53, 53, 57)], 'satin', 'macro_relief',
                                 'polyester', 135)]


def compass():
    field, ring = blank(), blank()
    star = []
    for i in range(16):
        a = -math.pi / 2 + math.pi * i / 8
        r = 119 if i % 2 == 0 else 48
        star.append((210 + math.cos(a) * r, 160 + math.sin(a) * r))
    for y in range(30, 290):
        for x in range(80, 340):
            dx, dy = x - 210, y - 160
            d = math.hypot(dx, dy)
            if inside(x, y, star):
                field[y * W + x] = int((math.atan2(dy, dx) + math.pi) / (math.pi / 4)) % 3
            if 127 <= d <= 137 or 102 <= d <= 112:
                ring[y * W + x] = 0
    return (225, 223, 210), [layer(field, [(18, 117, 81), (202, 163, 75), (137, 35, 45)],
                                   'short_45', 'macro_relief', 'polyester'),
                              layer(ring, [(210, 177, 97)], 'satin', 'silky', 'rayon')]


def workwear():
    field, border, motif = blank(), blank(), blank()
    for y in range(43, 278):
        for x in range(62, 358):
            dx, dy = max(abs(x - 210) - 124, 0), max(abs(y - 160) - 92, 0)
            if dx * dx + dy * dy <= 24 ** 2:
                i = y * W + x
                if abs(x - 210) > 128 or abs(y - 160) > 96 or dx * dx + dy * dy > 12 ** 2:
                    border[i] = 0
                else:
                    field[i] = 0
                r = math.hypot(x - 210, y - 155)
                if 30 < r < 45 or abs(y - 210) < 12 and abs(x - 210) < 76:
                    motif[i] = 0
                elif abs(x - 210) < 11 and abs(y - 155) < 66:
                    motif[i] = 1
    return (121, 109, 86), [layer(field, [(73, 82, 55)], 'tatami', 'heavy', 'cotton'),
                              layer(border, [(174, 146, 101)], 'satin', 'heavy', 'cotton'),
                              layer(motif, [(186, 96, 64), (218, 202, 165)],
                                    'tatami', 'heavy', 'cotton', 135)]


def macro():
    mask = blank()
    palette = [(18, 18, 22), (28, 90, 160), (38, 108, 178), (48, 126, 196),
               (193, 142, 63), (148, 35, 51)]
    for y in range(60, 260):
        for x in range(22, 398):
            if x % 94 < 5:
                continue
            band = (x - 22) // 94
            color = (0, 1 + min(2, (y - 60) // 67), 4, 5)[band]
            mask[y * W + x] = color
    return (35, 37, 40), [layer(mask, palette, 'short_45', 'macro_relief',
                                 'polyester', 45, 16.5)]
