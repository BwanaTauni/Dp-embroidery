"""Чтение BMP: 24/32 бита BI_RGB и 8-битная палитра."""

import struct
from pathlib import Path

from src.errors import ChevronError
from src.raster import Raster

BMP_SIGNATURE = b"BM"


def _bad(detail):
    raise ChevronError("invalid_image", detail=detail)


def _data(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, (str, Path)):
        try:
            return Path(value).read_bytes()
        except OSError as exc:
            raise ChevronError("input_read", detail=str(exc)) from exc
    if hasattr(value, "read"):
        return _data(value.read())
    _bad("Нужны байты BMP или путь к файлу.")


def _header(data):
    if len(data) < 54 or data[:2] != BMP_SIGNATURE:
        _bad("Неверная подпись или заголовок BMP.")
    file_size = struct.unpack_from("<I", data, 2)[0]
    offset = struct.unpack_from("<I", data, 10)[0]
    dib = struct.unpack_from("<I", data, 14)[0]
    if dib < 40 or 14 + dib > len(data) or offset < 14 + dib:
        _bad("Неверный размер заголовка BMP.")
    fields = struct.unpack_from("<iiHHIIiiII", data, 18)
    width, height, planes, bpp, compression, _, _, _, used, _ = fields
    if width <= 0 or height == 0 or planes != 1:
        _bad("Неверный размер или число плоскостей BMP.")
    if bpp not in (8, 24, 32) or compression != 0:
        raise ChevronError("unsupported_format", detail="Нужен BMP 8/24/32 без сжатия BI_RGB.")
    if file_size and (file_size > len(data) or file_size < offset):
        _bad("Неверный размер файла BMP.")
    if offset > len(data):
        _bad("Пиксели BMP находятся за концом файла.")
    return width, height, bpp, dib, offset, used


def _palette(data, dib, offset, used):
    count = used or 256
    if count > 256 or 14 + dib + count * 4 > offset:
        _bad("Неверная палитра BMP.")
    start = 14 + dib
    return [tuple((data[i + 2], data[i + 1], data[i]))
            for i in range(start, start + count * 4, 4)]


def _pixels(data, width, height, bpp, offset, palette):
    stride = ((width * bpp + 31) // 32) * 4
    rows = abs(height)
    if offset + stride * rows > len(data):
        _bad("Неполные пиксели BMP.")
    rgb = bytearray(width * rows * 3)
    alpha = bytearray([255]) * (width * rows)
    for y in range(rows):
        source_y = y if height < 0 else rows - 1 - y
        row = data[offset + source_y * stride:offset + source_y * stride + stride]
        for x in range(width):
            index = y * width + x
            if bpp == 8:
                value = row[x]
                if value >= len(palette):
                    _bad("Индекс палитры BMP вне диапазона.")
                pixel = palette[value]
            elif bpp == 24:
                pos = x * 3
                pixel = (row[pos + 2], row[pos + 1], row[pos])
            else:
                pos = x * 4
                pixel = (row[pos + 2], row[pos + 1], row[pos])
                alpha[index] = row[pos + 3]
            rgb[index * 3:index * 3 + 3] = bytes(pixel)
    if bpp == 32 and not any(alpha):
        alpha[:] = b"\xff" * len(alpha)
    return Raster(width, rows, rgb, alpha)


def decode_bmp(value):
    """Прочитать BMP из байтов, пути или файла и вернуть Raster."""
    data = _data(value)
    width, height, bpp, dib, offset, used = _header(data)
    palette = _palette(data, dib, offset, used) if bpp == 8 else None
    return _pixels(data, width, height, bpp, offset, palette)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return value if isinstance(value, Raster) else decode_bmp(value)


decode = decode_bmp
read_bmp = decode_bmp
decode_bmp_bytes = decode_bmp
__all__ = ["BMP_SIGNATURE", "decode_bmp", "decode", "read_bmp", "decode_bmp_bytes", "run"]
