"""Гладь по поперечным пролётам: повёрнутые ряды и стежки по границам."""
import math
from src.errors import ChevronError
from src.nodes.fills import Sample
from src.nodes.stitch_macro import _end_jitter
from src.nodes.satin_phase import integrate
from src.physical_config import SATIN_NARROW_FACTOR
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
    physical = bool(layout.get('texture_preset'))
    if physical and count > 1 and width - (count - 1) * max_length < 2.4 * layout['thickness']:
        count -= 1
    step = max_length if physical else width / count
    for along, index, across in points:
        tile = min(count - 1, max(0, int((along - left) / step)))
        length = width - tile * step if tile == count - 1 else step
        u = max(-1.0, min(1.0, 2 * (along - left - tile * step) / length - 1))
        v = across - (row + 0.5) * layout['row_gap']
        k1 = (row * 2017 + tile * 131 + label * 8191) & 0x7fffff
        k2 = ((row & 255) << 16) ^ (tile & 65535)
        if layout.get('texture_preset'):
            full = max(length, 2.4 * layout['thickness'])
            position = (u + 1) * length / 2 + (full - length) / 2
            sample = FanSample(2 * position / full - 1, v, k1, k2, full, position, 0)
            sample.lighting = layout['texture_preset']
            sample.angle = math.radians(layout.get('angle_deg', 0.0))
            out[index] = sample
        else:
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



def _distance(labels, width, height):
    """Расстояние до края области: два прохода восьмисвязной сетки."""
    dist = [0.0 if value == 255 else float(width + height + 2) for value in labels]
    for reverse in (False, True):
        ys = range(height - 1, -1, -1) if reverse else range(height)
        xs = range(width - 1, -1, -1) if reverse else range(width)
        offsets = ((1, 0), (0, 1), (1, 1), (-1, 1)) if reverse else (
            (-1, 0), (0, -1), (-1, -1), (1, -1))
        for y in ys:
            for x in xs:
                i = y * width + x
                if labels[i] == 255:
                    continue
                for dx, dy in offsets:
                    xx, yy = x + dx, y + dy
                    step = math.hypot(dx, dy)
                    if not (0 <= xx < width and 0 <= yy < height):
                        dist[i] = min(dist[i], step)
                    elif labels[yy * width + xx] != labels[i]:
                        dist[i] = min(dist[i], step)
                    else:
                        dist[i] = min(dist[i], dist[yy * width + xx] + step)
    return dist

def _gradients(labels, width, height, dist):
    """Градиент расстояния к краю, нулевой вне данной области."""
    gradients = {}
    for i, label in enumerate(labels):
        if label == 255:
            continue
        y, x = divmod(i, width)
        def at(xx, yy):
            if 0 <= xx < width and 0 <= yy < height and labels[yy * width + xx] == label:
                return dist[yy * width + xx]
            return 0.0
        gradients[i] = ((at(x + 1, y) - at(x - 1, y)) / 2,
                        (at(x, y + 1) - at(x, y - 1)) / 2)
    return gradients

def _normals(labels, width, height, gradients):
    """Непрерывные направления из сглаженного тензора градиентов расстояния."""
    result = {}
    for i in gradients:
        y, x = divmod(i, width)
        xx = xy = yy = 0.0
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                px, py = x + dx, y + dy
                if not (0 <= px < width and 0 <= py < height):
                    continue
                j = py * width + px
                if labels[j] != labels[i]:
                    continue
                gx, gy = gradients.get(j, (0.0, 0.0))
                weight = 1.0 / (1 + dx * dx + dy * dy)
                xx += weight * gx * gx
                xy += weight * gx * gy
                yy += weight * gy * gy
        theta = 0.5 * math.atan2(2.0 * xy, xx - yy)
        result[i] = (math.cos(theta), math.sin(theta))
    return result


def _smooth_normals(labels, width, height, normals):
    """Сгладить линии нормалей и переходы на углах и в развилках."""
    result = {}
    for i, (nx, ny) in normals.items():
        y, x = divmod(i, width)
        ax = ay = total = 0.0
        conflict = False
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                xx, yy = x + dx, y + dy
                if not (0 <= xx < width and 0 <= yy < height):
                    continue
                j = yy * width + xx
                if labels[j] != labels[i] or j not in normals:
                    continue
                a, b = normals[j]
                if abs(a*nx + b*ny) < .5:
                    conflict = conflict or abs(dx)+abs(dy) == 1
                    continue
                weight = 1.0 / (1.0 + dx * dx + dy * dy)
                ax += weight * (a * a - b * b)
                ay += weight * 2 * a * b
                total += weight
        coherence = math.hypot(ax, ay) / total if total else 0.0
        if coherence < 0.12:
            ax += 0.2 * total * (nx * nx - ny * ny)
            ay += 0.2 * total * 2 * nx * ny
        theta = 0.5 * math.atan2(ay, ax)
        result[i] = (nx, ny) if conflict else (math.cos(theta), math.sin(theta))
    return result


def _ray(labels, width, height, x, y, nx, ny, limit):
    """Расстояние от центра пикселя до противоположного края области."""
    label = labels[y * width + x]
    distance = 0.5
    while distance <= limit:
        xx = math.floor(x + 0.5 + nx * distance)
        yy = math.floor(y + 0.5 + ny * distance)
        if not (0 <= xx < width and 0 <= yy < height) or labels[yy * width + xx] != label:
            return distance
        distance += 0.5
    return distance


def _fan_skew(normals, i, width, height, nx, ny):
    """Местный изгиб нормали вдоль касательной для асимметрии конуса."""
    y, x = divmod(i, width)
    xx, yy = round(x - ny), round(y + nx)
    if not (0 <= xx < width and 0 <= yy < height):
        return 0.0
    other = normals.get(yy * width + xx)
    if other is None:
        return 0.0
    ax, ay = other
    if ax * nx + ay * ny < 0:
        ax, ay = -ax, -ay
    return max(-0.25, min(0.25, 0.5 * ((ax - nx) * -ny + (ay - ny) * nx)))


class FanSample(Sample):
    """Образец с геометрией концов и веерным сужением для макронити."""
    __slots__ = ('taper_bias', 'length_px', 's_px', 'near_jitter', 'far_jitter',
                 'lighting', 'angle')

    def __init__(self, u, v, k1, k2, length, position, skew):
        super().__init__(u, v, k1, k2, 1.0)
        self.taper_bias = max(-0.35, min(0.35, skew * 1.4))
        self.length_px, self.s_px = length, position
        self.lighting = self.angle = None
        self.near_jitter = max(-0.8, min(0.8, _end_jitter(k1, k2, False)))
        self.far_jitter = max(-0.8, min(0.8, _end_jitter(k1, k2, True)))


def cross_stroke(labels, width, height, layout, max_length):
    """Образцы по нормалям к локальной средней линии узких фигур."""
    if len(labels) != width * height or width < 1 or height < 1:
        raise ChevronError('data.corrupt', 'неверный размер меток')
    if not math.isfinite(max_length) or max_length <= 0:
        raise ChevronError('params.range', 'недопустимая длина стежка')
    dist = _distance(labels, width, height)
    normals = _normals(labels, width, height, _gradients(labels, width, height, dist))
    normals = _smooth_normals(labels, width, height, normals)
    phase = (integrate(labels, width, height, normals, layout['row_gap'])
             if layout.get('texture_preset') else None)
    # узкие сатиновые колонки: сжатый шаг ряда, нити тоньше
    gap = layout['row_gap'] * SATIN_NARROW_FACTOR
    out = {}
    for index, (nx, ny) in normals.items():
        y, x = divmod(index, width)
        left = _ray(labels, width, height, x, y, -nx, -ny, max_length)
        right = _ray(labels, width, height, x, y, nx, ny, max_length)
        if left + right > max_length:
            continue
        u = max(-1.0, min(1.0, (left - right) / (left + right)))
        across = phase[index] if phase is not None else -ny * (x + .5) + nx * (y + .5)
        row = math.floor(across / gap)
        skew = _fan_skew(normals, index, width, height, nx, ny)
        v = (across - (row + 0.5) * gap) / (1.0 + skew * u)
        k1 = (row * 2017 + labels[index] * 8191) & 0x7fffff
        length = left + right
        full = max(length, 2.4 * layout['thickness']) if layout.get('texture_preset') else length
        position = left + (full - length) / 2
        sample = FanSample(2 * position / full - 1, v, k1, row & 0x7fffff, full, position, skew)
        sample.lighting = layout.get('texture_preset')
        sample.angle = math.atan2(ny, nx)
        out[index] = sample
    return out
