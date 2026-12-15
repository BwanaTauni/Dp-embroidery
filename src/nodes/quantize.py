"""Уменьшение числа цветов с прозрачной меткой 255 и стабильной палитрой."""

from src.errors import ChevronError
from src.nodes.color_metric import redmean_squared
from src.nodes.median_cut import median_cut
from src.raster import Raster

TRANSPARENT = 255
TRANSPARENT_INDEX = TRANSPARENT
TRANSPARENT_LABEL = TRANSPARENT
BACKGROUND = TRANSPARENT


class Quantized:
    """Палитра RGB, метки по строкам, копия картинки и число пикселей по цветам."""

    def __init__(self, palette, labels, raster, counts):
        self.palette = tuple(palette)
        self.labels = bytes(labels)
        self.raster = raster
        self.counts = tuple(counts)

    @property
    def width(self): return self.raster.width

    @property
    def height(self): return self.raster.height

    @property
    def size(self): return self.raster.size

    @property
    def pixel_count(self): return len(self.labels)

    @property
    def color_count(self): return len(self.palette)

    @property
    def transparent_count(self): return self.labels.count(TRANSPARENT)

    @property
    def indices(self): return self.labels

    @property
    def indexed(self): return self.labels

    @property
    def image(self): return self.raster

    @property
    def colors(self): return self.palette

    @property
    def alpha(self): return self.raster.alpha

    @property
    def mask(self): return self.raster.mask()

    def __getattr__(self, name):
        return getattr(self.raster, name)

    def __iter__(self):
        return iter((self.palette, self.labels))

    def __len__(self): return 2

    def __getitem__(self, key):
        if type(key) is int:
            return (self.palette, self.labels)[key]
        if isinstance(key, str) and key in ("palette", "labels", "raster", "counts", "width",
                                            "height", "size", "indices", "image", "colors",
                                            "alpha", "mask", "color_count", "transparent_count"):
            return getattr(self, key)
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __eq__(self, other):
        if isinstance(other, Quantized):
            return (self.palette, self.labels, self.raster, self.counts) == (
                other.palette, other.labels, other.raster, other.counts)
        if isinstance(other, (tuple, list)):
            return tuple(self) == tuple(other)
        return NotImplemented


def _count(n_colors, options):
    values = [value for value in options if value is not None]
    if n_colors != 16:
        values.append(n_colors)
    if values and any(value != values[0] for value in values):
        raise ChevronError("invalid_params", detail="Укажите одно число цветов.")
    return values[0] if values else n_colors


def _histogram(raster):
    result = {}
    for index, alpha in enumerate(raster.alpha):
        if not alpha:
            continue
        start = index * 3
        rgb = (raster.rgb[start], raster.rgb[start + 1], raster.rgb[start + 2])
        result[rgb] = result.get(rgb, 0) + 1
    return result


def _nearest(rgb, palette):
    best, distance = 0, float("inf")
    for index, color in enumerate(palette):
        current = redmean_squared(rgb, color)
        if current < distance:
            best, distance = index, current
    return best


def _assign(raster, palette, histogram):
    lookup = {rgb: _nearest(rgb, palette) for rgb in histogram} if palette else {}
    out = raster.copy()
    labels = bytearray([TRANSPARENT]) * raster.pixel_count
    counts = [0] * len(palette)
    for index, alpha in enumerate(raster.alpha):
        if not alpha:
            continue
        start = index * 3
        rgb = (raster.rgb[start], raster.rgb[start + 1], raster.rgb[start + 2])
        label = lookup[rgb]
        labels[index] = label
        counts[label] += 1
        out.rgb[start:start + 3] = bytes(palette[label])
    return labels, out, counts


def quantize(raster, n_colors=16, *, colors=None, color_count=None, max_colors=None,
             count=None, k=None):
    """Сохранить альфу; метка 255 — только для альфы 0, не для отдельной нити."""
    if not isinstance(raster, Raster):
        raise ChevronError("invalid_params", detail="Нужна картинка Raster.")
    n_colors = _count(n_colors, (colors, color_count, max_colors, count, k))
    histogram = _histogram(raster)
    palette = median_cut(histogram, n_colors)
    labels, out, counts = _assign(raster, palette, histogram)
    return Quantized(palette, labels, out, counts)


def quantize_raster(raster, n_colors=16, **options):
    return quantize(raster, n_colors, **options).raster


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Raster):
        return quantize(value)
    if isinstance(value, dict):
        source = next((value[key] for key in ("raster", "image", "input", "data")
                       if key in value), None)
        options = {key: value[key] for key in ("n_colors", "colors", "color_count", "max_colors",
                                               "count", "k") if key in value}
        return quantize(source, **options)
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return quantize(value[0], value[1])
    return quantize(value)


quantize_image = quantize
reduce_colors = quantize
__all__ = ["TRANSPARENT", "TRANSPARENT_INDEX", "TRANSPARENT_LABEL", "BACKGROUND", "Quantized",
           "quantize", "quantize_image", "quantize_raster", "reduce_colors", "run"]
