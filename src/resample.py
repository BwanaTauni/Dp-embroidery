"""Подгонка картинки: contain, cover, stretch и изменение размера."""

import math

from src.errors import ChevronError
from src.raster import Raster

MODES = ("contain", "cover", "stretch")


def _target(width, height):
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ChevronError("invalid_size", detail="Ширина и высота должны быть положительными.")
    return width, height


def _mode(mode):
    if not isinstance(mode, str) or mode.lower() not in MODES:
        raise ChevronError("invalid_params", detail="Режим: contain, cover или stretch.")
    return mode.lower()


def _background(value):
    if value is None:
        return (0, 0, 0, 0)
    if type(value) is int and 0 <= value <= 255:
        return (value, value, value, 255)
    try:
        raw = bytes(value)
    except (TypeError, ValueError) as exc:
        raise ChevronError("invalid_color", detail="Фон должен содержать 3 или 4 канала.") from exc
    if len(raw) == 3:
        raw += b"\xff"
    if len(raw) != 4:
        raise ChevronError("invalid_color", detail="Фон должен содержать 3 или 4 канала.")
    return tuple(raw)


def _center(target, scaled):
    return (target - scaled) // 2 if target >= scaled else -((scaled - target) // 2)


def compute_layout(source_width, source_height, width, height, mode="contain"):
    """Вернуть ширину, высоту и смещение увеличенной картинки."""
    source_width, source_height = _target(source_width, source_height)
    width, height = _target(width, height)
    mode = _mode(mode)
    if mode == "stretch":
        return width, height, 0, 0
    scale_x, scale_y = width / source_width, height / source_height
    scale = min(scale_x, scale_y) if mode == "contain" else max(scale_x, scale_y)
    scaled_w = max(1, int(source_width * scale + 0.5))
    scaled_h = max(1, int(source_height * scale + 0.5))
    if mode == "contain":
        scaled_w, scaled_h = min(width, scaled_w), min(height, scaled_h)
    else:
        scaled_w, scaled_h = max(width, scaled_w), max(height, scaled_h)
    return scaled_w, scaled_h, _center(width, scaled_w), _center(height, scaled_h)


def _axis(position, source, scaled):
    if scaled >= source:
        index = min(source - 1, int((position + 0.5) * source / scaled))
        return index, index, 0.0
    coordinate = (position + 0.5) * source / scaled - 0.5
    coordinate = min(source - 1.0, max(0.0, coordinate))
    first = int(math.floor(coordinate))
    second = min(source - 1, first + 1)
    return first, second, coordinate - first


def _pixel(raster, x, y):
    index = y * raster.width + x
    start = index * 3
    return raster.rgb[start], raster.rgb[start + 1], raster.rgb[start + 2], raster.alpha[index]


def _sample(raster, x, y, scaled_w, scaled_h):
    x0, x1, fx = _axis(x, raster.width, scaled_w)
    y0, y1, fy = _axis(y, raster.height, scaled_h)
    if x0 == x1 and y0 == y1:
        return _pixel(raster, x0, y0)
    weights = ((x0, y0, (1 - fx) * (1 - fy)), (x1, y0, fx * (1 - fy)),
               (x0, y1, (1 - fx) * fy), (x1, y1, fx * fy))
    alpha = red = green = blue = 0.0
    for px, py, weight in weights:
        if not weight:
            continue
        r, g, b, a = _pixel(raster, px, py)
        alpha += a * weight
        red += r * a * weight
        green += g * a * weight
        blue += b * a * weight
    if alpha <= 0:
        return 0, 0, 0, 0
    return (int(red / alpha + 0.5), int(green / alpha + 0.5),
            int(blue / alpha + 0.5), int(alpha + 0.5))


def resample(raster, width, height=None, mode="contain", background=(0, 0, 0, 0)):
    """Подогнать Raster; уменьшение сглаживает, увеличение берёт ближайший пиксель."""
    if not isinstance(raster, Raster):
        raise ChevronError("invalid_params", detail="Нужна картинка Raster.")
    if isinstance(width, (tuple, list)) and len(width) == 2:
        if isinstance(height, str) and mode == "contain":
            mode = height
        width, height = width
    width, height = _target(width, height)
    mode = _mode(mode)
    bg = _background(background)
    scaled_w, scaled_h, offset_x, offset_y = compute_layout(
        raster.width, raster.height, width, height, mode)
    out = Raster.blank(width, height, bg)
    for y in range(height):
        sy = y - offset_y
        if not 0 <= sy < scaled_h:
            continue
        for x in range(width):
            sx = x - offset_x
            if not 0 <= sx < scaled_w:
                continue
            pixel = _sample(raster, sx, sy, scaled_w, scaled_h)
            index = y * width + x
            start = index * 3
            out.rgb[start:start + 3] = bytes(pixel[:3])
            out.alpha[index] = pixel[3]
    return out


def contain(raster, width, height=None, background=(0, 0, 0, 0)):
    return resample(raster, width, height, "contain", background)


def cover(raster, width, height=None, background=(0, 0, 0, 0)):
    return resample(raster, width, height, "cover", background)


def stretch(raster, width, height=None, background=(0, 0, 0, 0)):
    return resample(raster, width, height, "stretch", background)


resize = resample
fit = resample
__all__ = ["MODES", "compute_layout", "resample", "resize", "fit",
           "contain", "cover", "stretch"]
