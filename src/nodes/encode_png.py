"""Запись стабильного RGB8 PNG без внешних библиотек."""

import struct
import zlib
from pathlib import Path

from src.errors import ChevronError
from src.raster import Raster

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def encode_rgb(width, height, rgb):
    """Записать RGB-байты в PNG; фильтр 0 и один блок IDAT."""
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ChevronError("invalid_size", detail="Размер PNG должен быть положительным.")
    if width > 0x7fffffff or height > 0x7fffffff:
        raise ChevronError("invalid_size", detail="Размер PNG слишком большой.")
    try:
        rgb = bytes(rgb)
    except (TypeError, ValueError) as exc:
        raise ChevronError("invalid_color", detail="Нужны RGB-байты.") from exc
    if len(rgb) != width * height * 3:
        raise ChevronError("invalid_color", detail="Неверное число RGB-байтов.")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(height))
    return (PNG_SIGNATURE + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def encode_png(raster, height=None, rgb=None, background=(255, 255, 255)):
    """Кодировать Raster или (width, height, rgb); прозрачность наложить на фон."""
    if isinstance(raster, Raster):
        if height is not None and rgb is None and not isinstance(height, int):
            background = height
        data = raster.flatten_rgb(background) if any(a != 255 for a in raster.alpha) else raster.rgb
        return encode_rgb(raster.width, raster.height, data)
    if type(raster) is int and height is not None and rgb is not None:
        return encode_rgb(raster, height, rgb)
    raise ChevronError("invalid_params", detail="Нужен Raster или ширина, высота и RGB-байты.")


def write_png(path, raster, background=(255, 255, 255)):
    data = encode_png(raster, background=background)
    try:
        return Path(path).write_bytes(data)
    except OSError as exc:
        raise ChevronError("output_write", detail=str(exc)) from exc


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return encode_png(value) if isinstance(value, Raster) else value


encode = encode_png
encode_png_bytes = encode_png
__all__ = ["PNG_SIGNATURE", "encode_rgb", "encode_png", "write_png", "encode",
           "encode_png_bytes", "run"]
