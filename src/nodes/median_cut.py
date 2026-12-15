"""Детерминированное разбиение цветов по медиане с учётом частоты."""

from collections.abc import Mapping

from src.errors import ChevronError


def validate_count(value):
    if type(value) is not int or not 1 <= value <= 16:
        raise ChevronError("invalid_params", detail="Число цветов должно быть от 1 до 16.")
    return value


def _is_rgb(value):
    return (isinstance(value, (tuple, list, bytes, bytearray)) and len(value) == 3
            and all(type(channel) is int for channel in value))


def _color(value):
    if not _is_rgb(value) or any(not 0 <= channel <= 255 for channel in value):
        raise ChevronError("invalid_color", detail="Нужны три канала RGB от 0 до 255.")
    return tuple(value)


def _entries(histogram):
    if isinstance(histogram, Mapping):
        items = histogram.items()
    elif _is_rgb(histogram):
        items = ((histogram, 1),)
    else:
        if isinstance(histogram, (str, bytes, bytearray)):
            raise ChevronError("invalid_color", detail="Нужна таблица цветов и частот.")
        try:
            items = iter(histogram)
        except TypeError as exc:
            raise ChevronError("invalid_color", detail="Нужна таблица цветов и частот.") from exc
    colors = {}
    for item in items:
        if _is_rgb(item):
            rgb, weight = item, 1
        else:
            try:
                rgb, weight = item
            except (TypeError, ValueError) as exc:
                raise ChevronError("invalid_color", detail="Нужны цвет и его частота.") from exc
        rgb = _color(rgb)
        if type(weight) is not int or weight < 0:
            raise ChevronError("invalid_color", detail="Частота цвета должна быть неотрицательной.")
        if weight:
            colors[rgb] = colors.get(rgb, 0) + weight
    return sorted(colors.items())


class _Box:
    def __init__(self, colors):
        self.colors = colors
        self.weight = sum(weight for _, weight in colors)
        low = [min(rgb[i] for rgb, _ in colors) for i in range(3)]
        high = [max(rgb[i] for rgb, _ in colors) for i in range(3)]
        ranges = [high[i] - low[i] for i in range(3)]
        self.axis = max(range(3), key=lambda i: (ranges[i], -i))
        self.span = ranges[self.axis]

    def split(self):
        ordered = sorted(self.colors, key=lambda item: (item[0][self.axis], item[0]))
        left = 0
        best = None
        for index in range(1, len(ordered)):
            left += ordered[index - 1][1]
            if ordered[index - 1][0][self.axis] == ordered[index][0][self.axis]:
                continue
            score = abs(self.weight - 2 * left)
            if best is None or score < best[0]:
                best = score, index
        if best is None:
            return None
        index = best[1]
        return _Box(ordered[:index]), _Box(ordered[index:])

    def average(self):
        totals = [sum(rgb[i] * weight for rgb, weight in self.colors) for i in range(3)]
        return tuple((total + self.weight // 2) // self.weight for total in totals)


def median_cut(histogram, n_colors=16):
    """Вернуть до n_colors цветов; частые первыми, одинаковые частоты по RGB."""
    n_colors = validate_count(n_colors)
    entries = _entries(histogram)
    if not entries:
        return ()
    boxes = [_Box(entries)]
    while len(boxes) < min(n_colors, len(entries)):
        candidates = [i for i, box in enumerate(boxes) if box.span]
        if not candidates:
            break
        selected = max(candidates, key=lambda i: (boxes[i].span * boxes[i].weight,
                                                  boxes[i].span, boxes[i].weight, -i))
        parts = boxes[selected].split()
        if parts is None:
            break
        boxes[selected:selected + 1] = parts
    boxes.sort(key=lambda box: (-box.weight, box.average()))
    return tuple(box.average() for box in boxes)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Mapping) and "histogram" in value:
        return median_cut(value["histogram"], value.get("n_colors", value.get("colors", 16)))
    if isinstance(value, (tuple, list)) and len(value) == 2 and type(value[1]) is int:
        if isinstance(value[0], (Mapping, tuple, list)):
            return median_cut(value[0], value[1])
    return median_cut(value)


palette_from_histogram = median_cut
__all__ = ["validate_count", "median_cut", "palette_from_histogram", "run"]
