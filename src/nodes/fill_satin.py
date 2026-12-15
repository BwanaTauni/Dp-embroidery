"""Гладь по поперечным пролётам: повёрнутые ряды и стежки по границам."""
import math

from src.errors import ChevronError
from src.nodes.fills import Sample


def spans(labels, width, height, layout):
    """Сгруппировать пиксели меток по повёрнутым рядам и связным пролётам."""
    if width < 1 or height < 1 or len(labels) != width * height:
        raise ChevronError('data.corrupt', 'неверный размер меток')
    gap = layout['row_gap']
    c, s = layout.get('angle_cos', 1.0), layout.get('angle_sin', 0.0)
    rows = {}
    for y in range(height):
        for x in range(width):
            index = y * width + x
            label = labels[index]
            if label == 255:
                continue
            dx, dy = x + 0.5 - width / 2, y + 0.5 - height / 2
            along, across = c * dx + s * dy, -s * dx + c * dy
            row = math.floor(across / gap)
            rows.setdefault((label, row), []).append((along, index, across))
    for (label, row), points in sorted(rows.items()):
        points.sort()
        start = 0
        for i in range(1, len(points)):
            if points[i][0] - points[i - 1][0] > 1.5:
                yield label, row, points[start:i]
                start = i
        yield label, row, points[start:]


def span_width(points):
    """Длина связного пролёта от края до края в пикселях."""
    return points[-1][0] - points[0][0] + 1.0


def add_span(out, label, row, points, layout, max_length):
    """Записать гладь; широкие пролёты делятся на допустимые стежки."""
    if max_length <= 0 or not math.isfinite(max_length):
        raise ChevronError('params.range', 'недопустимая длина стежка')
    left = points[0][0] - 0.5
    width = span_width(points)
    count = max(1, math.ceil(width / max_length))
    length = width / count
    for along, index, across in points:
        tile = min(count - 1, max(0, int((along - left) / length)))
        u = max(-1.0, min(1.0, 2 * (along - left - tile * length) / length - 1))
        v = across - (row + 0.5) * layout['row_gap']
        k1 = (row * 2017 + tile * 131 + label * 8191) & 0x7fffff
        k2 = ((row & 255) << 16) ^ (tile & 65535)
        out[index] = Sample(u, v, k1, k2, 1.0)


def prepare(labels, width, height, layout, max_length=16.0):
    """Метка пикселя -> образец глади с учётом формы и угла."""
    out = {}
    for label, row, points in spans(labels, width, height, layout):
        add_span(out, label, row, points, layout, max_length)
    return out


def run(data):
    """Пропуск данных соседних узлов стенда."""
    return bytes(data)
