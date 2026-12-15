"""Детерминированная ткань и определение фоновой метки по границе кадра."""
from collections import Counter

from src.errors import ChevronError
from src.raster import Raster

BASES = {'felt_dark': (41, 42, 45), 'felt_light': (226, 218, 201),
         'gabardine': (153, 147, 135), 'twill': (105, 107, 111)}


def color_at(x, y, base):
    """RGB ткани в точке: войлок, полотняное или диагональное переплетение."""
    if base not in BASES:
        raise ChevronError('params.range', f'неизвестная ткань {base!r}')
    n = ((x * 73856093) ^ (y * 19349663) ^ ((x * y + 7) * 83492791)) & 0xffffffff
    grain = ((n ^ (n >> 13) ^ (n >> 21)) % 9) - 4
    if base == 'gabardine':
        grain += 3 if (x + y) % 2 == 0 else -3
    elif base == 'twill':
        grain += 7 if (x - y) % 5 in (0, 1) else -3
    return tuple(max(0, min(255, c + grain)) for c in BASES[base])


def make(width, height, base):
    """Растр ткани без прозрачности, одинаковый при каждом запуске."""
    if base not in BASES:
        raise ChevronError('params.range', f'неизвестная ткань {base!r}')
    data = bytearray()
    for y in range(height):
        for x in range(width):
            data.extend(color_at(x, y, base))
    return Raster(width, height, data, None)


def background_labels(labels, width, height):
    """Прозрачность важнее границы; иначе большинство на границе — фон."""
    if len(labels) != width * height or width < 1 or height < 1:
        raise ChevronError('data.corrupt', 'неверный размер меток')
    if 255 in labels:
        return bytearray(labels)
    border = list(labels[:width])
    if height > 1:
        border.extend(labels[(height - 1) * width:height * width])
    for y in range(1, height - 1):
        border.append(labels[y * width])
        if width > 1:
            border.append(labels[y * width + width - 1])
    counts = Counter(border)
    label, count = min(counts.items(), key=lambda item: (-item[1], item[0]))
    if count * 2 <= len(border):
        return bytearray(labels)
    return bytearray(255 if value == label else value for value in labels)


def shadow(rgb, labels, width, height, x, y):
    """Мягкая двухпиксельная тень справа и снизу от зашитого кластера."""
    strength = 0
    for dx, dy, amount in ((-1, 0, 24), (0, -1, 24), (-1, -1, 18), (-2, -2, 9)):
        xx, yy = x + dx, y + dy
        if 0 <= xx < width and 0 <= yy < height and labels[yy * width + xx] != 255:
            strength = max(strength, amount)
    return tuple(max(0, c - strength) for c in rgb)


def run(data):
    """Пропуск данных соседних узлов при проверке цепочки."""
    return bytes(data)
