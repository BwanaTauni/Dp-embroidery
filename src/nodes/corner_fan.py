"""Веерные стежки в области острых вершин растровых фигур."""
import math

from src.nodes.fill_satin import FanSample

STEPS = 32
DIRECTIONS = tuple((math.cos(math.tau * i / STEPS), math.sin(math.tau * i / STEPS))
                   for i in range(STEPS))


def _sectors(labels, width, height, x, y, radius):
    """Измерить видимый сектор фигуры на окружности вокруг вершины."""
    label = labels[y * width + x]
    values = []
    for dx, dy in DIRECTIONS:
        xx, yy = round(x + radius * dx), round(y + radius * dy)
        values.append(0 <= xx < width and 0 <= yy < height and labels[yy * width + xx] == label)
    starts = [i for i in range(STEPS) if values[i] and not values[(i - 1) % STEPS]]
    if len(starts) != 1:
        return None
    start = starts[0]
    length = 0
    while length < STEPS and values[(start + length) % STEPS]:
        length += 1
    if not 2 <= length <= 6:
        return None
    return (start + (length - 1) / 2) * math.tau / STEPS


def vertices(labels, width, height, thread):
    """Отыскать отдельные острые концы без повторов по одной вершине."""
    found = []
    radius = max(3, round(thread * 2))
    for y in range(1, height - 1, 2):
        for x in range(1, width - 1, 2):
            i = y * width + x
            label = labels[i]
            if label == 255 or all(labels[j] == label for j in (i-1, i+1, i-width, i+width)):
                continue
            if any(label == lab and (x - vx) ** 2 + (y - vy) ** 2 < radius ** 2
                   for vx, vy, lab, _ in found):
                continue
            axis = _sectors(labels, width, height, x, y, radius)
            if axis is not None:
                found.append((x, y, label, axis))
    return found


def _stitch(x, y, vx, vy, axis, label, thread, preset):
    """Квантованный луч с биссектрисой и опорой на половину ширины нити."""
    dx, dy = x - vx, y - vy
    angle = math.atan2(dy, dx)
    relative = (angle - axis + math.pi) % math.tau - math.pi
    ray = round(relative / .18)
    theta = axis + ray * .18
    along = dx * math.cos(theta) + dy * math.sin(theta) + .5 * thread
    across = -dx * math.sin(theta) + dy * math.cos(theta)
    length = max(2.4 * thread, 4.5 * thread)
    position = max(0.0, min(length, along))
    sample = FanSample(2 * position / length - 1, across, label * 8191, ray, length, position, 0)
    sample.lighting, sample.angle = preset, theta
    return sample


def apply(out, labels, width, height, layout):
    """Перекрыть область в радиусе четырёх нитей веерными стежками."""
    thread = layout['thickness']
    radius = 4.0 * thread
    for vx, vy, label, axis in vertices(labels, width, height, thread):
        x0, x1 = max(0, int(vx - radius)), min(width, int(vx + radius + 1))
        y0, y1 = max(0, int(vy - radius)), min(height, int(vy + radius + 1))
        for y in range(y0, y1):
            for x in range(x0, x1):
                i = y * width + x
                if labels[i] != label or (x-vx)**2 + (y-vy)**2 > radius ** 2:
                    continue
                out[i] = _stitch(x, y, vx, vy, axis, label, thread, layout['texture_preset'])
    return out


def run(value):
    """Пропуск для проверки последовательности узлов."""
    return bytes(value)
