"""Расстояние redmean и таблица 15-битных цветов для быстрого подбора."""

import math

from src.errors import ChevronError
from src.nodes.catalog import CATALOG

LUT_SIZE = 1 << 15
LEVELS = tuple((value * 255 + 15) // 31 for value in range(32))
CATALOG_RGB = tuple(item.rgb for item in CATALOG)


def _rgb(value):
    if isinstance(value, dict):
        value = value.get("rgb", value.get("hex"))
    if isinstance(value, str):
        raw = value.lstrip("#")
        if len(raw) == 3:
            raw = "".join(c * 2 for c in raw)
        if len(raw) != 6:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет.")
        try:
            value = tuple(int(raw[i:i+2], 16) for i in (0, 2, 4))
        except ValueError as exc:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет.") from exc
    if not isinstance(value, (tuple, list, bytes, bytearray)) or len(value) < 3:
        raise ChevronError("invalid_color", detail="Нужны три канала RGB.")
    rgb = tuple(value[:3])
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgb):
        raise ChevronError("invalid_color", detail="Каналы RGB должны быть от 0 до 255.")
    return rgb


def _squared(a, b):
    r = (a[0] + b[0]) / 2
    dr, dg, db = a[0]-b[0], a[1]-b[1], a[2]-b[2]
    return (2+r/256)*dr*dr + 4*dg*dg + (2+(255-r)/256)*db*db

def redmean_squared(a, b):
    return _squared(_rgb(a), _rgb(b))


def redmean(a, b):
    return math.sqrt(redmean_squared(a, b))


def rgb15(value):
    r, g, b = _rgb(value)
    return ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)


def _unpack(index):
    return LEVELS[(index >> 10) & 31], LEVELS[(index >> 5) & 31], LEVELS[index & 31]

def unpack15(index):
    if type(index) is not int or not 0 <= index < LUT_SIZE:
        raise ChevronError("invalid_color", detail="Индекс 15-битного цвета вне диапазона.")
    return _unpack(index)


def _nearest(rgb, colors):
    best, distance = 0, float("inf")
    for index, color in enumerate(colors):
        current = _squared(rgb, color)
        if current < distance:
            best, distance = index, current
    return best


def build_lut(colors=CATALOG):
    colors = tuple(_rgb(color) for color in colors)
    if not colors or len(colors) > 256:
        raise ChevronError("invalid_color", detail="Таблица требует от 1 до 256 цветов.")
    result = bytearray(LUT_SIZE)
    for index in range(LUT_SIZE):
        result[index] = _nearest(_unpack(index), colors)
    return bytes(result)


LUT = build_lut()
LUT15 = LUT
COLOR_LUT = LUT


def nearest_index(value, exact=False):
    rgb = _rgb(value)
    return _nearest(rgb, CATALOG_RGB) if exact else LUT[rgb15(rgb)]


def nearest_thread(value, exact=False):
    return CATALOG[nearest_index(value, exact)]


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return redmean(value[0], value[1])
    return nearest_thread(value)


redmean_distance = redmean
distance = redmean
pack15 = rgb15
lut_index = rgb15
nearest_color = nearest_thread
__all__ = ["LUT_SIZE", "LEVELS", "CATALOG_RGB", "LUT", "LUT15", "COLOR_LUT",
           "redmean", "redmean_distance",
           "redmean_squared", "distance", "rgb15", "pack15", "lut_index", "unpack15",
           "build_lut", "nearest_index", "nearest_thread", "nearest_color", "run"]
