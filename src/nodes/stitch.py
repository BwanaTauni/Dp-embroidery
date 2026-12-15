"""Объём и свет одного стежка; таблицы готовятся до обработки пикселей."""

import math
from collections.abc import Mapping
from functools import lru_cache

from src.errors import ChevronError
from src.nodes.fills import Sample
from src.params import DEFAULT_STYLE, merge_style

TABLE_SIZE = 257
_TABLE_MAX = TABLE_SIZE - 1


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ChevronError("invalid_params", detail=f"{name} должно быть конечным числом.")
    return float(value)


def _angle(value):
    value = _number(value, "Угол")
    if not -360 <= value <= 360:
        raise ChevronError("invalid_params", detail="Угол должен быть от -360 до 360 градусов.")
    return value


def _width(value):
    value = _number(value, "Толщина")
    if value <= 0:
        raise ChevronError("invalid_params", detail="Толщина должна быть больше нуля.")
    return value


def _style(value):
    if isinstance(value, Mapping) and ("stitch" in value or "style" in value):
        return merge_style(value)
    return merge_style(style=value)


@lru_cache(maxsize=64)
def _tables(p, q, puncture, spec):
    taper, hole, shine = [], [], []
    for index in range(TABLE_SIZE):
        t = index / _TABLE_MAX
        taper.append((1 - t ** p) ** q)
        hole.append(1 - puncture * (1 - t) ** 2)
        shine.append((1 - t * t) ** (spec / 2))
    return tuple(taper), tuple(hole), tuple(shine)


def build_tables(style=None):
    style = _style(style)
    return _tables(style["taper_p"], style["taper_q"], style["puncture_k"], style["spec_exp"])


TAPER_LUT, PUNCTURE_LUT, SPECULAR_LUT = build_tables()
TAPER_TABLE = TAPER_LUT
PUNCTURE_TABLE = PUNCTURE_LUT
SPECULAR_TABLE = SPECULAR_LUT


def _index(value):
    return min(_TABLE_MAX, max(0, int(value * _TABLE_MAX + 0.5)))


def _sample(value):
    if isinstance(value, Sample): return value
    if isinstance(value, Mapping):
        try: return Sample(**value)
        except TypeError as exc:
            raise ChevronError("invalid_params", detail="Неверные поля Sample.") from exc
    if isinstance(value, (tuple, list)) and len(value) in (4, 5): return Sample(*value)
    raise ChevronError("invalid_params", detail="Нужен образец Sample.")


def _rgb(value):
    if isinstance(value, Mapping): value = value.get("rgb", value.get("hex", value.get("color")))
    if isinstance(value, str):
        raw = value.strip().lstrip("#")
        if len(raw) == 3: raw = "".join(c * 2 for c in raw)
        if len(raw) != 6:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет нити.")
        try: value = tuple(int(raw[i:i+2], 16) for i in (0, 2, 4))
        except ValueError as exc:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет нити.") from exc
    if not isinstance(value, (tuple, list, bytes, bytearray)) or len(value) not in (3, 4):
        raise ChevronError("invalid_color", detail="Нужны три канала RGB нити.")
    rgb = tuple(value[:3])
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgb):
        raise ChevronError("invalid_color", detail="Каналы RGB должны быть от 0 до 255.")
    return rgb


def grain(k1, k2, salt=0):
    if type(k1) is not int or type(k2) is not int or type(salt) is not int:
        raise ChevronError("invalid_params", detail="Зёрна должны быть целыми.")
    value = (k1 * 374761393 + k2 * 668265263 + salt * 1442695041) & 0xffffffff
    value = ((value ^ (value >> 13)) * 1274126177) & 0xffffffff
    value ^= value >> 16
    return (value & 0xffff) / 32767.5 - 1


class StitchKernel:
    def __init__(self, style=None, angle=0.0, width=1.0):
        self.style = _style(style)
        self.angle = _angle(angle)
        self.width = _width(width)
        self.half = max(self.width / 2, self.style["min_half_px"])
        self.orientation = 0.75 + 0.25 * math.cos(math.radians(self.angle))
        self.tables = build_tables(self.style)

    def coverage(self, sample):
        sample = _sample(sample)
        return min(1.0, self.tables[0][_index(abs(sample.u))] * sample.extra)

    def shade(self, sample, color):
        if sample is None: return None
        sample = _sample(sample)
        if sample.extra == 0: return None
        rgb = _rgb(color)
        taper, hole, shine = self.tables
        index = _index(abs(sample.u))
        light = self.style["ambient"] + self.style["diffuse"] * taper[index] * self.orientation
        hole_index = _index(min(1.0, abs(sample.v_px) / self.half))
        light *= hole[hole_index]
        noise = self.style["fiber_amp"] * grain(sample.k1, sample.k2)
        noise += self.style["stitch_amp"] * grain(sample.k1, sample.k2, 1)
        light *= max(0.0, 1 + noise)
        highlight = self.style["sheen"] * shine[index] * self.orientation
        return tuple(min(255, max(0, int(channel * light + (255-channel * light) * highlight
                                         + 0.5))) for channel in rgb)


def shade(sample, color, style=None, *, angle=0.0, width=1.0):
    return StitchKernel(style, angle, width).shade(sample, color)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Sample): return shade(value, (255,255,255))
    if isinstance(value, Mapping):
        sample = value.get("sample")
        if sample is None:
            sample = {key: value[key] for key in ("u", "v_px", "k1", "k2", "extra") if key in value}
        return shade(sample, value.get("color", (255,255,255)), value.get("style"),
                     angle=value.get("angle", 0), width=value.get("width", 1))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return shade(value[0], value[1])
    return shade(value, (255,255,255))


stitch = shade
render_stitch = shade
__all__ = ["TABLE_SIZE", "TAPER_LUT", "PUNCTURE_LUT", "SPECULAR_LUT", "TAPER_TABLE",
           "PUNCTURE_TABLE", "SPECULAR_TABLE", "build_tables", "grain", "StitchKernel",
           "shade", "stitch", "render_stitch", "run"]
