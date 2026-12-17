"""Большой герб для визуальной проверки.

Запуск: python -m tools.audit_crest
"""
import math
import time
from tools.audit_common import SIZE, blank, cloth, paint, crop, save, composite, _segment, text_mask
from tools.portfolio_shapes import inside


def shield():
    field, border = blank(), blank()
    outer = [(128, 214), (772, 214), (756, 591), (694, 677), (450, 822),
             (206, 677), (144, 591)]
    inner = [(151, 237), (749, 237), (733, 579), (673, 653), (450, 788),
             (227, 653), (167, 579)]
    for y in range(214, 823):
        for x in range(128, 773):
            if not inside(x, y, outer):
                continue
            i = y * SIZE + x
            if not inside(x, y, inner):
                border[i] = 0
            elif abs(x-450) < 11 or abs(y-510) < 11:
                field[i] = 0
            elif y < 510:
                field[i] = 1 if x < 450 else 2
            else:
                field[i] = 3 + min(7, max(0, (x-150)//75))
    palette = [(210, 164, 66), (15, 119, 77), (145, 25, 45)]
    palette += [(18+i*2, 40+i*3, 83+i*6) for i in range(8)]
    return field, border, palette


def crown():
    mask = blank()
    points = [(258, 185), (231, 73), (316, 116), (370, 36), (450, 112),
              (530, 36), (584, 116), (669, 73), (642, 185)]
    for y in range(35, 187):
        for x in range(230, 670):
            if inside(x, y, points):
                mask[y*SIZE+x] = 0
    return mask


def ornament():
    mask = blank()
    for side in (-1, 1):
        points = [(450+side*int(195+100*math.sin(t*.11)), 710-int(t*8)) for t in range(36)]
        for a, b in zip(points, points[1:]):
            _segment(mask, SIZE, SIZE, a, b, 8)
        for i in range(2, len(points)-3, 4):
            x, y = points[i]
            _segment(mask, SIZE, SIZE, (x, y), (x+side*34, y-25), 10)
    return mask


def lettering():
    mask = blank()
    for i, ch in enumerate('СИБИРЬ'):
        x = 215+i*83
        y = 284+.00065*(x-450)**2
        text_mask(mask, SIZE, SIZE, ch, x, y, 11.5, 30)
    return mask


def main():
    start = time.perf_counter()
    image = cloth((32, 34, 38))
    field, border, colors = shield()
    paint(image, field, colors, 'tatami', 'silky', 'rayon')
    paint(image, border, [(184, 139, 56)], 'satin', 'heavy', 'cotton')
    paint(image, crown(), [(225, 177, 63)], 'tatami', 'silky', 'metallic')
    paint(image, ornament(), [(225, 177, 63)], 'satin', 'silky', 'metallic')
    paint(image, lettering(), [(230, 220, 187)], 'satin', 'silky', 'rayon')
    composite(image, crop(image, 345, 300), 670, 670)
    save(image, 'preview_test_1_crest.png', start)


if __name__ == '__main__':
    main()
