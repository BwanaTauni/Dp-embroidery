"""Определение формата по байтам и чтение PNG, BMP, PPM или SVG."""

import re
from pathlib import Path

from src.errors import ChevronError
from src.nodes.decode_bmp import decode_bmp
from src.nodes.decode_png import PNG_SIGNATURE, decode_png
from src.nodes.decode_ppm import decode_ppm

_SVG_ROOT = re.compile(br"<(?:[A-Za-z_][\w.-]*:)?svg(?:\s|/?>)", re.I)


def _data(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, (str, Path)):
        try:
            return Path(value).read_bytes()
        except OSError as exc:
            code = "input_not_found" if isinstance(exc, FileNotFoundError) else "input_read"
            raise ChevronError(code, detail=str(exc)) from exc
    if hasattr(value, "read"):
        return _data(value.read())
    raise ChevronError("invalid_params", detail="Нужны байты изображения или путь к файлу.")


def _svg(data):
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    data = re.sub(br"<!--.*?-->", b"", data, flags=re.S)
    return _SVG_ROOT.search(data) is not None


def sniff_format(value):
    """Вернуть png, bmp, ppm, svg или None, если формат неизвестен."""
    data = _data(value)
    if data.startswith(PNG_SIGNATURE):
        return "png"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith((b"P3", b"P6")):
        return "ppm"
    if _svg(data):
        return "svg"
    return None


def _svg_image(data):
    try:
        from src.nodes.svg_raster import rasterize_svg
    except ImportError as exc:
        raise ChevronError("unsupported_format", detail="Чтение SVG появится в W9.") from exc
    return rasterize_svg(data)


def load_image(value, format=None):
    """Определить формат и вернуть Raster; SVG подключается в W9."""
    if hasattr(value, "width") and hasattr(value, "height") and hasattr(value, "rgb"):
        return value
    data = _data(value)
    name = sniff_format(data) if format is None else str(format).lower().lstrip(".")
    if name == "png":
        return decode_png(data)
    if name == "bmp":
        return decode_bmp(data)
    if name in ("ppm", "p3", "p6"):
        return decode_ppm(data)
    if name == "svg":
        return _svg_image(data)
    raise ChevronError("unsupported_format", detail="Неизвестный формат изображения.")


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return load_image(value)


detect_format = sniff_format
sniff = sniff_format
load = load_image
__all__ = ["sniff_format", "detect_format", "sniff", "load_image", "load", "run"]
