"""Прямые смещённые стежки татами с однопроходной кромкой из глади."""
import math
from src.errors import ChevronError
from src.physical_config import capsule_height, merged_physics, TATAMI_MICRO_STEP
from src.nodes.fills import Sample
import src.nodes.fill_satin as satin
from src.nodes.corner_fan import apply as corner_fan
from src.thread_config import (row_spacing, SHORT45_LENGTH, SHORT45_SPACING, SHORT45_JITTER,
                               ORGANIC_LENGTH_JITTER, ORGANIC_ANGLE, ORGANIC_LIGHT,
                               TEXTURE_PRESETS, PHYSICAL_PRESETS)
def _edge(labels, width, height, index):
    y, x = divmod(index, width)
    label = labels[index]
    def outside(xx, yy):
        return not (0 <= xx < width and 0 <= yy < height) or labels[yy * width + xx] != label
    left, right = outside(x - 1, y), outside(x + 1, y)
    top, bottom = outside(x, y - 1), outside(x, y + 1)
    return (left or right or top or bottom), int(right) - int(left), int(bottom) - int(top)
def _border_sample(labels, width, height, index, row, label, max_length):
    edge, nx, ny = _edge(labels, width, height, index)
    if not edge: return None
    y, x = divmod(index, width)
    if nx == 0 and ny == 0:
        nx = 1
    norm = math.hypot(nx, ny)
    position = (-ny * (x + 0.5) + nx * (y + 0.5)) / norm
    u = 2 * ((position / max_length) % 1.0) - 1
    return Sample(u, 0.0, (row * 2017 + label * 8191) & 0x7fffff,
                  index & 0x7fffff, 1.0)
def _noise(row, col, salt=0):
    value = (row * 73856093 ^ col * 19349663 ^ salt * 83492791) & 0xffffffff
    value = ((value ^ (value >> 16)) * 0x7feb352d) & 0xffffffff
    value = ((value ^ (value >> 15)) * 0x846ca68b) & 0xffffffff
    return 2.0 * (value ^ (value >> 16)) / 0xffffffff - 1.0
def _boundary(row, col, length):
    phase = 0.5 * _noise(row, 0, 1)
    return length * (col + phase + ORGANIC_LENGTH_JITTER * 0.5 * _noise(row, col, 2))
def _interval(row, along, length):
    col = math.floor(along / length - 0.5 * _noise(row, 0, 1))
    if along < _boundary(row, col, length):
        col -= 1
    elif along >= _boundary(row, col + 1, length):
        col += 1
    return col, _boundary(row, col, length), _boundary(row, col + 1, length)
class OrganicSample(satin.FanSample):
    __slots__ = ('under', 'preset', 'adjacent', 'underlay', 'width_scale', 'height_scale')
def _organic_sample(label, row, along, across, layout, length, left, right, column=None):
    exact = layout.get('physical_exact', False)
    shift = ((0., .5, .25, .75)[row % 4] if exact else (row & 1)*.5) * length
    if not layout.get('texture_preset'): shift = 0.0
    if exact:
        col = math.floor((along + shift) / length) if column is None else column
        start = (col + .055 * _noise(row, col, 2)) * length
        end = (col + 1 + .055 * _noise(row, col + 1, 2)) * length
    elif column is None:
        col, start, end = _interval(row, along + shift, length)
    else:
        col, start, end = column, _boundary(row, column, length), _boundary(row, column + 1, length)
    start, end = start - shift, end - shift; joint = start
    start, end = max(left, start), min(right, end + 0.55)
    if end <= start:
        start = max(left, min(along, right - 0.001))
        end = min(right, start + length)
    pos = max(0.0, min(end - start, along - start))
    u = 2 * pos / (end - start) - 1
    tilt = math.tan(math.radians(ORGANIC_ANGLE * _noise(row, col, 3)))
    v = (across - (row + 0.5) * layout['row_gap'] - tilt * (along - (start + end) / 2)
         + layout.get('micro_step', TATAMI_MICRO_STEP) * ((row & 1) * 2 - 1) * 0.75)
    k1 = (row * 2017 + col * 131 + label * 8191) & 0x7fffff
    k2 = ((row & 255) << 16) ^ (col & 65535)
    sample = OrganicSample(u, v, k1, k2, end - start, pos, 0.0)
    sample.extra = 1.0 + ORGANIC_LIGHT * _noise(row, col, 4)
    sample.under = sample.adjacent = sample.underlay = None
    sample.width_scale = sample.height_scale = 1.0; sample.preset = layout.get('texture_preset')
    sample.angle = math.radians(layout.get('angle_deg', 0.0))
    if column is None and left < joint and joint <= along < joint + .55:
        sample.under = _organic_sample(label, row, along, across, layout, length,
                                        left, right, col - 1)
    return sample
def _packed_sample(label, row, along, across, layout, length, left, right):
    sample = _organic_sample(label, row, along, across, layout, length, left, right)
    preset = sample.preset
    if preset is None:
        return sample
    gap = layout['row_gap']
    offset = across - (row + .5) * gap
    radius = layout['thickness'] * PHYSICAL_PRESETS[preset][0] * 1.05 / 2
    if abs(offset) >= gap - radius - .5:
        neighbor = row + (1 if offset >= 0 else -1)
        sample.adjacent = _organic_sample(label, neighbor, along, across, layout,
                                          length, left, right)
    if layout.get('physical_exact') and layout.get('fill_mode') == 'tatami':
        base = _organic_sample(label, row, along, across, layout, length * .55, left, right)
        base.width_scale = base.height_scale = .85
        sample.underlay = base
    return sample
def _height(sample, shader):
    preset = getattr(sample, 'preset', None) or sample.lighting
    settings = merged_physics(preset, shader.material)
    width = shader.thickness * settings['w_mult'] * getattr(sample, 'width_scale', 1.0)
    d = sample.v_px / (width / 2)
    if abs(d) >= 1:
        return 0.0
    height = capsule_height(d, sample.s_px, sample.length_px, settings)
    return height * getattr(sample, 'height_scale', 1.0)
def _physical_layers(shader, color, sample, height_buf, index):
    adjacent = getattr(sample, 'adjacent', None)
    candidates = [sample, getattr(sample, 'under', None), adjacent,
                  getattr(sample, 'underlay', None)]
    if adjacent is not None: candidates.append(adjacent.under)
    heights = sorted(((_height(item, shader), item) for item in candidates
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
    if max_length <= 0 or not math.isfinite(max_length):
        raise ChevronError('params.range', 'недопустимая длина стежка')
    left, right = points[0][0] - 0.5, points[-1][0] + 0.5
    for along, index, across in points:
        edge = (None if layout.get('texture_preset') else
                _border_sample(labels, width, height, index, row, label, max_length))
        out[index] = edge or _packed_sample(label, row, along, across, layout,
                                             max_length, left, right)
def _boundary_jitter(row, label, far):
    value = (row * 73856093 ^ label * 19349663 ^ (83492791 if far else 2971215073))
    value = (value ^ (value >> 13)) & 65535
    return SHORT45_JITTER * (2.0 * value / 65535.0 - 1.0)
def _short_span(out, label, row, points, layout):
    p = TEXTURE_PRESETS.get(layout.get('texture_preset'))
    factor = 1.6 if layout.get('physical_exact') else (p['length'] if p else SHORT45_LENGTH)
    length = layout['thickness'] * factor
    if layout.get('physical_exact'):
        width = points[-1][0] - points[0][0] + 1.0
        width *= .92 * (1.0 + .08 * _noise(row, label, 9))
        length = max(2.4 * layout['thickness'], min(5.5 * layout['thickness'], width))
    left = points[0][0] - 0.5 + _boundary_jitter(row, label, False)
    right = points[-1][0] + 0.5 + _boundary_jitter(row, label, True)
    if right - left < 0.25:
        left, right = points[0][0] - 0.5, points[-1][0] + 0.5
    for along, index, across in points:
        out[index] = _packed_sample(label, row, along, across, layout, length, left, right)
def _selected_span(out, label, row, points, layout, maxlen, labels, width, height, mode):
    physical = layout.get('physical_exact', False)
    span, thread = satin.span_width(points), layout['thickness']
    if mode == 'auto' and physical:
        mode = 'satin' if span < 3 * thread else 'short_45' if span < 7 * thread else 'tatami'
    if mode == 'short_45':
        _short_span(out, label, row, points, layout)
    elif mode == 'satin' or (mode == 'auto' and span <= maxlen):
        satin.add_span(out, label, row, points, layout, max(maxlen, span) if physical else maxlen)
    else:
        preset = TEXTURE_PRESETS.get(layout.get('texture_preset'))
        length = thread * (4.8 if physical else preset['length']) if preset else maxlen
        if physical:
            factor = {'silky': 5.8, 'plush': 4.5, 'heavy': 3.8, 'macro_relief': 5.2}
            length = min(span, thread*factor[layout['texture_preset']])
        local = dict(layout, fill_mode='tatami') if physical else layout
        add_span(out, label, row, points, local, length, labels, width, height)
def prepare(labels, width, height, layout, max_length=16.0, mode='tatami', density_px=None):
    if mode not in ('auto', 'satin', 'tatami', 'short_45'):
        raise ChevronError('params.range', f'неизвестный тип застила {mode!r}')
    if density_px is not None:
        if not math.isfinite(density_px) or density_px <= 0:
            raise ChevronError('params.range', 'недопустимая плотность')
        layout = dict(layout, row_gap=row_spacing(layout['thickness'],
                                                  density_px / layout['thickness']))
    physical = bool(layout.get('texture_preset') and layout.get('fill_mode'))
    if physical:
        gap = .55 if mode == 'satin' else {
            'silky': .82, 'plush': .85, 'heavy': .91, 'macro_relief': .88}[layout['texture_preset']]
        layout = dict(layout, physical_exact=True, row_gap=layout['thickness'] * gap)
    elif mode == 'short_45':
        layout = dict(layout, row_gap=layout['thickness'] * SHORT45_SPACING)
    out = {}
    for label, row, points in satin.spans(labels, width, height, layout):
        _selected_span(out, label, row, points, layout, max_length, labels, width, height, mode)
    if density_px is not None and mode in ('auto', 'satin'):
        fan = dict(layout, row_gap=layout['thickness'] * .55) if physical else layout
        limit = (3 * layout['thickness'] if mode == 'auto' else max(width, height) * 2)
        out.update(satin.cross_stroke(labels,width,height,fan,limit if physical else max_length))
    if physical and mode in ('auto', 'satin', 'tatami'):
        corner_fan(out, labels, width, height, layout)
    return out
def flood_background(labels, width, height):
    from src.nodes.fabric import background_labels
    marked = background_labels(labels, width, height)
    result = bytearray(labels)
    changed = next((i for i, v in enumerate(labels) if v != 255 and marked[i] == 255), None)
    if changed is None:
        return result
    label = labels[changed]
    border = list(range(width)) + list(range((height - 1) * width, height * width))
    border.extend(i for y in range(1, height - 1) for i in (y * width, (y + 1) * width - 1))
    todo = [i for i in border if result[i] == label]
    while todo:
        i = todo.pop()
        if result[i] != label:
            continue
        result[i] = 255
        y, x = divmod(i, width)
        todo.extend(yy * width + xx for xx, yy in ((x-1,y), (x+1,y), (x,y-1), (x,y+1))
                    if 0 <= xx < width and 0 <= yy < height and result[yy * width + xx] == label)
    return result
def run(data):
    return bytes(data)
