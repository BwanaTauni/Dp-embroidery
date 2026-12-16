"""Прямые смещённые стежки татами с однопроходной кромкой из глади."""
import math

from src.errors import ChevronError
from src.nodes.fills import Sample
import src.nodes.fill_satin as satin
from src.thread_config import row_spacing


def _edge(labels, width, height, index):
    """Четырёхсвязная граница области и локальная нормаль."""
    y, x = divmod(index, width)
    label = labels[index]
    def outside(xx, yy):
        return not (0 <= xx < width and 0 <= yy < height) or labels[yy * width + xx] != label
    left, right = outside(x - 1, y), outside(x + 1, y)
    top, bottom = outside(x, y - 1), outside(x, y + 1)
    return (left or right or top or bottom), int(right) - int(left), int(bottom) - int(top)


def _border_sample(labels, width, height, index, row, label, max_length):
    """Однопиксельный проход вдоль касательной к внешнему контуру."""
    edge, nx, ny = _edge(labels, width, height, index)
    if not edge:
        return None
    y, x = divmod(index, width)
    if nx == 0 and ny == 0:
        nx = 1
    norm = math.hypot(nx, ny)
    position = (-ny * (x + 0.5) + nx * (y + 0.5)) / norm
    u = 2 * ((position / max_length) % 1.0) - 1
    return Sample(u, 0.0, (row * 2017 + label * 8191) & 0x7fffff,
                  index & 0x7fffff, 1.0)


def add_span(out, label, row, points, layout, max_length, labels, width, height):
    """Непрерывные прямые ряды, соседние ряды сдвинуты на полстежка."""
    if max_length <= 0 or not math.isfinite(max_length):
        raise ChevronError('params.range', 'недопустимая длина стежка')
    for along, index, across in points:
        edge = _border_sample(labels, width, height, index, row, label, max_length)
        if edge is not None:
            out[index] = edge
            continue
        pos = along / max_length + (row & 1) * 0.5
        tile = math.floor(pos)
        u = 2 * (pos - tile) - 1
        v = across - (row + 0.5) * layout['row_gap']
        k1 = (row * 2017 + tile * 131 + label * 8191) & 0x7fffff
        k2 = ((row & 255) << 16) ^ (tile & 65535)
        out[index] = Sample(u, v, k1, k2, 1.0)


def prepare(labels, width, height, layout, max_length=16.0, mode='tatami', density_px=None):
    """Собрать образцы татами, глади или автоматического смешанного режима."""
    if mode not in ('auto', 'satin', 'tatami'):
        raise ChevronError('params.range', f'неизвестный тип застила {mode!r}')
    if density_px is not None:
        if not math.isfinite(density_px) or density_px <= 0:
            raise ChevronError('params.range', 'недопустимая плотность')
        layout = dict(layout, row_gap=row_spacing(layout['thickness'],
                                                  density_px / layout['thickness']))
    out = {}
    for label, row, points in satin.spans(labels, width, height, layout):
        if mode == 'satin' or (mode == 'auto' and satin.span_width(points) <= max_length):
            satin.add_span(out, label, row, points, layout, max_length)
        else:
            add_span(out, label, row, points, layout, max_length, labels, width, height)
    if density_px is not None and mode in ('auto', 'satin'):
        out.update(satin.cross_stroke(labels, width, height, layout, max_length))
    return out


def run(data):
    """Пропуск данных соседних узлов стенда."""
    return bytes(data)
