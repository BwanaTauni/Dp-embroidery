"""Полноразмерная проверка букв, перекрытий и острых вершин."""
import math
import time

from tools.audit_common import SIZE, blank, cloth, paint, save, composite, _segment, text_mask
from tools.portfolio_shapes import inside
from tools.preview_mega_portfolio import CURSIVE


def text_layers():
    bold, medium = blank(), blank()
    text_mask(bold, SIZE, SIZE, 'КРАСНОЯРСК', 55, 66, 11.8, 30)
    text_mask(medium, SIZE, SIZE, 'ВЕЛИКИЙ', 100, 222, 13.8, 26)
    return bold, medium


def script_layer(dx=0, dy=0):
    mask = blank()
    for word, start in (('Custom', 35), ('Stitch', 390)):
        scale, y = 8.2, 410 + dy
        for i, ch in enumerate(word):
            origin = start + dx + i * scale * 6
            for stroke in CURSIVE[ch]:
                points = [tuple(float(v) for v in pair.split(',')) for pair in stroke.split()]
                for a, b in zip(points, points[1:]):
                    aa = (origin+scale*(a[0]+(7-a[1])*.3), y+scale*a[1])
                    bb = (origin+scale*(b[0]+(7-b[1])*.3), y+scale*b[1])
                    _segment(mask, SIZE, SIZE, aa, bb, 13)
            if i < len(word)-1:
                _segment(mask, SIZE, SIZE, (origin+4*scale, y+7*scale),
                         (origin+6*scale, y+7*scale), 10)
    return mask


def star():
    field, rings = blank(), blank()
    cx, cy = 450, 590
    points = []
    for i in range(16):
        angle = -math.pi/2+i*math.pi/8
        radius = 118 if i % 2 == 0 else 49
        points.append((cx+radius*math.cos(angle), cy+radius*math.sin(angle)))
    for y in range(455, 726):
        for x in range(315, 586):
            i, dist = y*SIZE+x, math.hypot(x-cx, y-cy)
            if inside(x, y, points):
                field[i] = int((math.atan2(y-cy, x-cx)+math.pi)/(math.pi/4)) % 3
            if 125 <= dist <= 135 or 105 <= dist <= 115:
                rings[i] = 0
    return field, rings


def enlarged_detail(kind):
    """Отдельный расчёт 2× с нитью 8,4 px, без увеличения готового растра."""
    image = cloth((222, 220, 214), 220, 220)
    mask = blank(220, 220)
    if kind == 'letter':
        text_mask(mask, 220, 220, 'Ж', 48, 28, 22, 54)
    else:
        points = [(12, 192), (110, 15), (208, 192), (110, 130)]
        for y in range(220):
            for x in range(220):
                if inside(x, y, points):
                    mask[y*220+x] = 0
    paint(image, mask, [(34, 61, 86)] if kind == 'letter' else [(178, 131, 55)],
          'satin' if kind == 'letter' else 'auto', 'silky', 'rayon', 8.4)
    return image


def main():
    start = time.perf_counter()
    image = cloth((230, 227, 218))
    bold, medium = text_layers()
    paint(image, bold, [(23, 53, 81)], 'satin', 'silky', 'rayon')
    paint(image, medium, [(137, 35, 43)], 'satin', 'silky', 'rayon', angle=135)
    paint(image, script_layer(7, 7), [(65, 49, 39)], 'satin', 'silky', 'cotton')
    paint(image, script_layer(), [(202, 163, 75)], 'satin', 'silky', 'rayon')
    field, rings = star()
    paint(image, field, [(24, 109, 73), (178, 131, 55), (143, 31, 45)],
          'short_45', 'macro_relief', 'polyester')
    paint(image, rings, [(181, 142, 70)], 'satin', 'silky', 'metallic')
    composite(image, enlarged_detail('letter'), 26, 665)
    composite(image, enlarged_detail('star'), 654, 665)
    save(image, 'preview_test_2_typography.png', start)


if __name__ == '__main__':
    main()
