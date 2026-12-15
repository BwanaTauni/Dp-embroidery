"""Геометрия ёлочки: чередование рядов, веретено и промежутки."""

import math
from collections.abc import Mapping
from functools import lru_cache

from src.errors import ChevronError
from src.nodes.fills import FillStrategy, Sample, names, register


def _get(context, key, default=None):
    if isinstance(context, Mapping): return context.get(key, default)
    return getattr(context, key, default) if context is not None else default


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ChevronError("invalid_params", detail=f"{name} должно быть конечным числом.")
    return float(value)


def _positive(value, name):
    value = _number(value, name)
    if value <= 0:
        raise ChevronError("invalid_size", detail=f"{name} должно быть больше нуля.")
    return value


def _angle(value):
    value = _number(value, "Угол")
    if not -360 <= value <= 360:
        raise ChevronError("invalid_params", detail="Угол должен быть от -360 до 360 градусов.")
    return value


@lru_cache(maxsize=64)
def _rotation(angle):
    radians = math.radians(angle)
    return math.cos(radians), math.sin(radians)


def _inside(x, y, context):
    width = _get(context, "width")
    height = _get(context, "height")
    if width is not None and (type(width) is not int or width <= 0):
        raise ChevronError("invalid_size", detail="Ширина зоны должна быть положительной.")
    if height is not None and (type(height) is not int or height <= 0):
        raise ChevronError("invalid_size", detail="Высота зоны должна быть положительной.")
    if width is not None and not 0 <= x < width: return False
    if height is not None and not 0 <= y < height: return False
    bounds = _get(context, "bounds")
    if bounds is not None:
        if isinstance(bounds, Mapping):
            bounds = (bounds.get("x0"), bounds.get("y0"), bounds.get("x1"), bounds.get("y1"))
        if not isinstance(bounds, (tuple, list)) or len(bounds) != 4:
            raise ChevronError("invalid_size", detail="Зона должна содержать четыре границы.")
        x0, y0, x1, y1 = (_number(value, "Граница") for value in bounds)
        if x1 <= x0 or y1 <= y0:
            raise ChevronError("invalid_size", detail="Зона не должна быть пустой.")
        if not x0 <= x < x1 or not y0 <= y < y1: return False
    mask = _get(context, "mask")
    if mask is not None:
        if width is None or height is None or len(mask) != width * height:
            raise ChevronError("invalid_size", detail="Маска не совпадает с размером зоны.")
        if not mask[int(y) * width + int(x)]: return False
    return True


class ChevronSatinFill(FillStrategy):
    def __init__(self, angle=0.0, step=4.0, length=8.0, slope=0.5, gap=0.0, seed=0,
                 *, spacing=None, row_height=None, stitch_length=None):
        self.angle = _angle(angle)
        self.step = _positive(spacing if spacing is not None else
                              row_height if row_height is not None else step, "Шаг")
        self.length = _positive(stitch_length if stitch_length is not None else length, "Длина")
        self.slope = _number(slope, "Наклон")
        self.gap = _number(gap, "Промежуток")
        if not 0 <= self.gap <= 1:
            raise ChevronError("invalid_params", detail="Промежуток должен быть от 0 до 1.")
        if type(seed) is not int:
            raise ChevronError("invalid_params", detail="Зерно должно быть целым.")
        self.seed = seed

    def sample(self, x, y, context=None):
        x, y = _number(x, "Координата x"), _number(y, "Координата y")
        if not _inside(x, y, context): return None
        angle = _angle(_get(context, "angle", _get(context, "angle_deg", self.angle)))
        step = _positive(_get(context, "step", _get(context, "spacing",
                         _get(context, "row_height", self.step))), "Шаг")
        length = _positive(_get(context, "length", _get(context, "stitch_length", self.length)),
                           "Длина")
        slope = _number(_get(context, "slope", self.slope), "Наклон")
        style = _get(context, "style", {})
        gap = _get(context, "gap", _get(context, "gap_thread", _get(style, "gap_thread", self.gap)))
        gap = _number(gap, "Промежуток")
        if not 0 <= gap <= 1:
            raise ChevronError("invalid_params", detail="Промежуток должен быть от 0 до 1.")
        if gap == 1: return None
        seed = _get(context, "seed", self.seed)
        if type(seed) is not int:
            raise ChevronError("invalid_params", detail="Зерно должно быть целым.")
        cs, sn = _rotation(angle)
        tx, ty = x * cs + y * sn, -x * sn + y * cs
        row = math.floor(ty / step)
        along = tx + (row % 2) * length / 2
        phase = (along % (2 * length)) / length
        triangle = 1 - abs(phase - 1)
        center = (row + 0.5) * step + (triangle - 0.5) * step * slope
        half = step * (1 - gap) / 2
        u = (ty - center) / half
        if abs(u) > 1: return None
        segment = math.floor(along / length)
        local = along - segment * length
        v_px = min(local, length - local)
        k1 = (row * 73856093) ^ (segment * 19349663) ^ seed
        k2 = (row * 83492791) ^ (segment * 49979687) ^ (seed * 2654435761)
        return Sample(u, v_px, k1, k2)


DEFAULT_FILL = ChevronSatinFill()
if "chevron_satin" not in names():
    register("chevron_satin", DEFAULT_FILL)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Mapping) and "x" in value and "y" in value:
        return DEFAULT_FILL.sample(value["x"], value["y"], value.get("context"))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return DEFAULT_FILL.sample(value[0], value[1])
    return value


__all__ = ["ChevronSatinFill", "DEFAULT_FILL", "run"]
