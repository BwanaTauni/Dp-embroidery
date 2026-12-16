"""Детерминированное перекрытие близких цветов на концах стежков."""
from copy import copy


def overlap_px(cluster_id, stitch_idx):
    """Запас конца нити от 0,6 до 1,7988 пикселя."""
    return .6 + 1.2 * (((cluster_id * 73856093) ^ (stitch_idx * 19349663)) % 1000) / 1000.0


def _extended(sample, dx, dy, layout, label):
    """Продлить копию стежка на соседний пиксель в его собственной системе осей."""
    length = getattr(sample, 'length_px', None)
    pos = getattr(sample, 's_px', None)
    if not length or pos is None or not hasattr(sample, 'preset'):
        return None
    c, s = layout['angle_cos'], layout['angle_sin']
    along, across = c * dx + s * dy, -s * dx + c * dy
    extended = overlap_px(label, sample.k2)
    position = pos + along
    if not (-extended <= position <= length + extended):
        return None
    if min(abs(position), abs(length - position)) > extended:
        return None
    result = copy(sample)
    result.s_px = position + extended
    result.length_px = length + 2 * extended
    result.u = max(-1.0, min(1.0, 2 * result.s_px / result.length_px - 1))
    result.v_px += across
    result.under = result.adjacent = result.underlay = None
    return result


def interlock(labels, threads, samples, layout):
    """Поменять лишь соседние точки близких цветов, не выходя за силуэт."""
    w, h = layout['width'], layout['height']
    result, values = bytearray(labels), dict(samples)
    for i, sample in samples.items():
        label = labels[i]
        if label == 255 or label >= len(threads):
            continue
        y, x = divmod(i, w)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = x + dx, y + dy
            if not (0 <= xx < w and 0 <= yy < h):
                continue
            j = yy * w + xx
            other = labels[j]
            if other in (label, 255) or other >= len(threads) or result[j] != other:
                continue
            if max(abs(a - b) for a, b in zip(threads[label], threads[other])) >= 40:
                continue
            extension = _extended(sample, dx, dy, layout, label)
            if extension is not None:
                result[j], values[j] = label, extension
    return result, values


def run(value):
    """Пропустить данные при проверке цепочки узлов."""
    return bytes(value)


def backing(out, labels, threads, samples, shader):
    """Уложить плотную подкладку из нити внутри силуэта, под частичные стежки."""
    width, height = out.width, out.height
    cache, added = {}, []
    for i, source in samples.items():
        if not 0 <= i < len(labels) or labels[i] == 255 or out.alpha[i] == 255:
            continue
        y, x = divmod(i, width)
        if not (0 < x < width - 1 and 0 < y < height - 1):
            continue
        if any(labels[j] == 255 for j in (i - 1, i + 1, i - width, i + width)):
            continue
        label, phase = labels[i], (x + y) % 4
        if label >= len(threads) or not getattr(source, 'length_px', None):
            continue
        key = (label, phase, getattr(source, 'preset', None), getattr(source, 'lighting', None))
        if key not in cache:
            sample = copy(source)
            sample.v_px = (phase - 1.5) * shader.thickness * .16
            sample.s_px = sample.length_px / 2
            sample.u = 0.0
            shade, _ = shader.rgba(threads[label], sample)
            cache[key] = shade or tuple(round(c * .65) for c in threads[label])
        alpha = out.alpha[i]
        base = cache[key]
        for k in range(3):
            j = i * 3 + k
            out.rgb[j] = (out.rgb[j] * alpha + base[k] * (255 - alpha) + 127) // 255
        out.alpha[i] = 255
        if not alpha:
            added.append(i)
    return added
