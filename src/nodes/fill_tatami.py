"""Прямые смещённые стежки татами с однопроходной кромкой из глади."""
import math

from src.errors import ChevronError
from src.nodes.fills import Sample
import src.nodes.fill_satin as satin
from src.thread_config import (row_spacing, SHORT45_LENGTH, SHORT45_SPACING, SHORT45_JITTER,
                               ORGANIC_LENGTH_JITTER, ORGANIC_ANGLE, ORGANIC_LIGHT,
                               TEXTURE_PRESETS, PHYSICAL_PRESETS)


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


def _noise(row, col, salt=0):
    """Устойчивое число от минус единицы до единицы для стежка."""
    value = (row * 73856093 ^ col * 19349663 ^ salt * 83492791) & 0xffffffff
    value = ((value ^ (value >> 16)) * 0x7feb352d) & 0xffffffff
    value = ((value ^ (value >> 15)) * 0x846ca68b) & 0xffffffff
    return 2.0 * (value ^ (value >> 16)) / 0xffffffff - 1.0


def _boundary(row, col, length):
    """Соседние отрезки используют одну общую смещённую границу."""
    phase = 0.5 * _noise(row, 0, 1)
    return length * (col + phase + ORGANIC_LENGTH_JITTER * 0.5 * _noise(row, col, 2))


def _interval(row, along, length):
    """Найти непрерывный отрезок без пропусков и наложений."""
    col = math.floor(along / length - 0.5 * _noise(row, 0, 1))
    if along < _boundary(row, col, length):
        col -= 1
    elif along >= _boundary(row, col + 1, length):
        col += 1
    return col, _boundary(row, col, length), _boundary(row, col + 1, length)


class OrganicSample(satin.FanSample):
    """Образец верхней нити и необязательная нить под ней."""
    __slots__ = ('under', 'preset', 'adjacent')


def _organic_sample(label, row, along, across, layout, length, left, right, column=None):
    """Положение, наклон, яркость и подложенный конец соседнего стежка."""
    shift = (row & 1) * length * .5 if layout.get('texture_preset') else 0.0
    if column is None:
        col, start, end = _interval(row, along + shift, length)
    else:
        col, start, end = column, _boundary(row, column, length), _boundary(row, column + 1, length)
    start, end = start - shift, end - shift
    joint = start
    start, end = max(left, start), min(right, end + 0.55)
    if end <= start:
        start = max(left, min(along, right - 0.001))
        end = min(right, start + length)
    pos = max(0.0, min(end - start, along - start))
    u = 2 * pos / (end - start) - 1
    tilt = math.tan(math.radians(ORGANIC_ANGLE * _noise(row, col, 3)))
    v = across - (row + 0.5) * layout['row_gap'] - tilt * (along - (start + end) / 2)
    k1 = (row * 2017 + col * 131 + label * 8191) & 0x7fffff
    k2 = ((row & 255) << 16) ^ (col & 65535)
    sample = OrganicSample(u, v, k1, k2, end - start, pos, 0.0)
    sample.extra = 1.0 + ORGANIC_LIGHT * _noise(row, col, 4)
    sample.under = sample.adjacent = None
    sample.preset = layout.get('texture_preset')
    sample.angle = math.radians(layout.get('angle_deg', 0.0))
    if column is None and left < joint and joint <= along < joint + .55:
        sample.under = _organic_sample(label, row, along, across, layout, length,
                                        left, right, col - 1)
    return sample


def _packed_sample(label, row, along, across, layout, length, left, right):
    """Добавить соседний ряд только там, где цилиндры пересекаются."""
    sample = _organic_sample(label, row, along, across, layout, length, left, right)
    preset = sample.preset
    if preset is None:
        return sample
    gap = layout['row_gap']
    offset = across - (row + .5) * gap
    radius = layout['thickness'] * PHYSICAL_PRESETS[preset][0] / 2
    if abs(offset) >= gap - radius - .5:
        neighbor = row + (1 if offset >= 0 else -1)
        sample.adjacent = _organic_sample(label, neighbor, along, across, layout,
                                          length, left, right)
    return sample


def _height(sample, width):
    """Высота приподнятой цилиндрической нити и закруглённых концов."""
    preset = getattr(sample, 'preset', None) or sample.lighting
    width_mul, height_mul = PHYSICAL_PRESETS[preset][:2]
    d = sample.v_px / (width * width_mul / 2)
    if abs(d) >= 1:
        return 0.0
    axial = min(sample.s_px, sample.length_px - sample.s_px)
    cap = max(.35, min(1.0, (axial + .55) / max(.5, width * .4)))
    return height_mul * math.sqrt(max(0.0, 1.0 - d * d)) * cap


def _physical_layers(shader, color, sample, height_buf, index):
    """Сопоставить высоты соседних нитей до записи в пиксель."""
    adjacent = getattr(sample, 'adjacent', None)
    candidates = [sample, getattr(sample, 'under', None), adjacent]
    if adjacent is not None:
        candidates.append(adjacent.under)
    heights = sorted(((_height(item, shader.thickness), item) for item in candidates
                      if item is not None), key=lambda pair: pair[0], reverse=True)
    if not heights or heights[0][0] <= 0:
        return None, 0
    height, top = heights[0]
    if height_buf is not None:
        if height < height_buf[index]:
            return None, 0
        height_buf[index] = height
    pixel, alpha = shader.rgba(color, top)
    if pixel is not None and len(heights) > 1 and heights[1][0] > 0:
        shadow = 1.0 - .12 * min(1.0, heights[1][0] / height)
        pixel = tuple(round(c * shadow) for c in pixel)
    return pixel, alpha


def shade_layers(shader, color, sample, height_buf=None, index=None):
    """Верхний конец поверх затемнённого нижнего, только в улучшенной нити."""
    if not hasattr(shader, 'kernel'):
        return shader.rgba(color, sample)
    if getattr(sample, 'preset', None) or getattr(sample, 'lighting', None):
        return _physical_layers(shader, color, sample, height_buf, index)
    if not isinstance(sample, OrganicSample):
        return shader.rgba(color, sample)
    kernel = shader.kernel
    old_mode, old_puncture, old_ply = kernel.short_45, kernel.puncture_k, kernel.ply_k
    style = TEXTURE_PRESETS.get(sample.preset)
    kernel.short_45 = True
    kernel.puncture_k = style['puncture'] if style else .72
    kernel.ply_k *= style['twist'] if style else 1.0
    try:
        top, alpha = shader.rgba(color, sample)
        if sample.under is None:
            return top, alpha
        bottom, lower = shader.rgba(color, sample.under)
        if bottom is None or not lower:
            return top, alpha
        if top is None:
            return bottom, lower
        seam = style['seam'] if style else .80
        shadow = seam + (1.0 - seam) * min(1.0, sample.s_px / .55)
        top = tuple(round(c * shadow) for c in top)
        behind = (lower * (255 - alpha) + 127) // 255
        total = alpha + behind
        if not total:
            return None, 0
        shade = seam if style else .78
        rgb = tuple((top[k] * alpha + int(bottom[k] * shade) * behind + total // 2) // total
                    for k in range(3))
        return rgb, total
    finally:
        kernel.short_45, kernel.puncture_k, kernel.ply_k = old_mode, old_puncture, old_ply


def add_span(out, label, row, points, layout, max_length, labels, width, height):
    """Неровные ряды татами с прежним проходом по кромке."""
    if max_length <= 0 or not math.isfinite(max_length):
        raise ChevronError('params.range', 'недопустимая длина стежка')
    left, right = points[0][0] - 0.5, points[-1][0] + 0.5
    for along, index, across in points:
        edge = _border_sample(labels, width, height, index, row, label, max_length)
        out[index] = edge or _packed_sample(label, row, along, across, layout,
                                             max_length, left, right)


def _boundary_jitter(row, label, far):
    """Устойчивое смещение конца на границе двух областей."""
    value = (row * 73856093 ^ label * 19349663 ^ (83492791 if far else 2971215073))
    value = (value ^ (value >> 13)) & 65535
    return SHORT45_JITTER * (2.0 * value / 65535.0 - 1.0)


def _short_span(out, label, row, points, layout):
    """Короткие смещённые стежки, завершающиеся на границах цвета."""
    preset = TEXTURE_PRESETS.get(layout.get('texture_preset'))
    length = layout['thickness'] * (preset['length'] if preset else SHORT45_LENGTH)
    left = points[0][0] - 0.5 + _boundary_jitter(row, label, False)
    right = points[-1][0] + 0.5 + _boundary_jitter(row, label, True)
    if right - left < 0.25:
        left, right = points[0][0] - 0.5, points[-1][0] + 0.5
    for along, index, across in points:
        out[index] = _packed_sample(label, row, along, across, layout, length, left, right)


def prepare(labels, width, height, layout, max_length=16.0, mode='tatami', density_px=None):
    """Собрать образцы татами, глади или автоматического смешанного режима."""
    if mode not in ('auto', 'satin', 'tatami', 'short_45'):
        raise ChevronError('params.range', f'неизвестный тип застила {mode!r}')
    if density_px is not None:
        if not math.isfinite(density_px) or density_px <= 0:
            raise ChevronError('params.range', 'недопустимая плотность')
        layout = dict(layout, row_gap=row_spacing(layout['thickness'],
                                                  density_px / layout['thickness']))
    if mode == 'short_45' or (layout.get('texture_preset') and mode in ('tatami', 'auto')):
        layout = dict(layout, row_gap=layout['thickness'] * SHORT45_SPACING)
    out = {}
    for label, row, points in satin.spans(labels, width, height, layout):
        if mode == 'short_45':
            _short_span(out, label, row, points, layout)
        elif mode == 'satin' or (mode == 'auto' and satin.span_width(points) <= max_length):
            satin.add_span(out, label, row, points, layout, max_length)
        else:
            preset = TEXTURE_PRESETS.get(layout.get('texture_preset'))
            length = layout['thickness'] * preset['length'] if preset else max_length
            add_span(out, label, row, points, layout, length, labels, width, height)
    if density_px is not None and mode in ('auto', 'satin'):
        out.update(satin.cross_stroke(labels, width, height, layout, max_length))
    return out


def run(data):
    """Пропуск данных соседних узлов стенда."""
    return bytes(data)
