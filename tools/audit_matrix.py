"""Матрица видов застила, фактур и материалов нити."""
import time

from tools.audit_common import SIZE, blank, cloth, paint, save, text_mask
from tools.catalog_art import GLYPHS
import tools.portfolio_shapes as shapes

GLYPHS.update({
    "Ю": ("0,0 0,7", "0,3.5 2,3.5", "2,1 3,0 4,1 4,6 3,7 2,6 2,1"),
    "Ы": ("0,0 0,7 2,7 2,4 0,4", "4,0 4,7"),
    "Э": ("0,0 3,0 4,1 4,6 3,7 0,7", "1,3.5 4,3.5"),
    "З": ("0,0 3,0 4,1 4,2 2,3.5 4,5 4,6 3,7 0,7",),
    "Х": ("0,0 4,7", "4,0 0,7"),
})

ROWS = (
    (('ГЛАДЬ', 'satin', 'silky', 'rayon'), ('ТАТАМИ', 'tatami', 'silky', 'rayon'),
     ('КОРОТКИЕ', 'short_45', 'silky', 'rayon'), ('АВТО', 'auto', 'silky', 'rayon')),
    (('ШЁЛК', 'tatami', 'silky', 'rayon'), ('ПЛЮШ', 'tatami', 'plush', 'rayon'),
     ('ТЯЖЁЛЫЙ', 'tatami', 'heavy', 'rayon'), ('РЕЛЬЕФ', 'tatami', 'macro_relief', 'rayon')),
    (('ПОЛИЭСТЕР', 'tatami', 'silky', 'polyester'), ('ВИСКОЗА', 'tatami', 'silky', 'rayon'),
     ('ХЛОПОК', 'tatami', 'silky', 'cotton'), ('МЕТАЛЛ', 'tatami', 'silky', 'metallic')),
)


def sample_mask(column, row):
    """Кольцо и пересекающиеся полосы шириной 24 px, две контрастные нити."""
    mask = blank()
    x0, y0 = 43 + column*218, 60 + row*286
    for y in range(y0, y0+175):
        for x in range(x0, x0+180):
            xx, yy = x-x0, y-y0
            frame = min(xx, 179-xx, yy, 174-yy) < 24
            stroke = abs((xx-90) - (yy-87)*.8) < 12 or abs((xx-90) + (yy-87)*.8) < 12
            if frame or stroke:
                mask[y*SIZE+x] = 0 if xx+yy < 178 else 1
    return mask


def caption(image, text, x, y, size=2.0):
    """Технические подписи к образцам, не дополнительные вышитые слои."""
    mask = blank()
    text_mask(mask, SIZE, SIZE, text, x, y, size, 2.2)
    for i, label in enumerate(mask):
        if label != 255:
            image.rgb[i*3:i*3+3] = bytes((235, 232, 220))


def main():
    start = time.perf_counter()
    image = cloth((118, 118, 118))
    for row, cells in enumerate(ROWS):
        for column, (title, mode, preset, material) in enumerate(cells):
            colors = [(21, 21, 24), (201, 152, 59) if row == 2 or column%2 == 0
                      else (162, 39, 48)]
            paint(image, sample_mask(column, row), colors, mode, preset, material, 4.5)
            caption(image, title, 45+column*218, 244+row*286, 2.2)
    save(image, 'preview_test_3_matrix.png', start)


if __name__ == '__main__':
    main()
