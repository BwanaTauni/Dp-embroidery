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


def _candidate_runs(labels, width, height, dx, dy, max_length, best):
    """Выбрать короткие прямые пролёты по одному из четырёх направлений."""
    step = math.hypot(dx, dy)
    for y in range(height):
        for x in range(width):
            i = y * width + x
            label = labels[i]
            px, py = x - dx, y - dy
            if label == 255 or (0 <= px < width and 0 <= py < height
                                and labels[py * width + px] == label):
                continue
            run = []
            xx, yy = x, y
            while 0 <= xx < width and 0 <= yy < height and labels[yy * width + xx] == label:
                run.append((xx, yy))
                xx, yy = xx + dx, yy + dy
            length = (len(run) - 1) * step + 1.0
            if length > max_length:
                continue
            for pos, (xx, yy) in enumerate(run):
                index = yy * width + xx
                if index not in best or length < best[index][0]:
                    best[index] = (length, pos, dx, dy, step, len(run))


def cross_stroke(labels, width, height, layout, max_length):
    """Образцы поперечной глади: ближайшие края по четырём локальным направлениям."""
    if len(labels) != width * height or width < 1 or height < 1:
        raise ChevronError('data.corrupt', 'неверный размер меток')
    if not math.isfinite(max_length) or max_length <= 0:
        raise ChevronError('params.range', 'недопустимая длина стежка')
    best = {}
    for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
        _candidate_runs(labels, width, height, dx, dy, max_length, best)
    out = {}
    for index, (_, pos, dx, dy, step, count) in best.items():
        y, x = divmod(index, width)
        across = (-dy * (x + 0.5) + dx * (y + 0.5)) / step
        row = math.floor(across / layout['row_gap'])
        v = across - (row + 0.5) * layout['row_gap']
        u = 2.0 * (pos + 0.5) / count - 1.0
        k1 = (row * 2017 + labels[index] * 8191) & 0x7fffff
        out[index] = Sample(u, v, k1, row & 0x7fffff, 1.0)
    return out
