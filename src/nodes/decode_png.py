"""Чтение 8-битных PNG: типы 0/2/3/4/6, фильтры 0–4 и CRC."""

import struct
import sys
import zlib
from pathlib import Path

from src.errors import ChevronError
from src.raster import Raster

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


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
    _bad("Нужны байты PNG или путь к файлу.")


def _chunk(data, pos):
    if len(data) - pos < 12:
        _bad("Неполный блок PNG.")
    size = struct.unpack(">I", data[pos:pos + 4])[0]
    if size > len(data) - pos - 12:
        _bad("Неполные данные блока PNG.")
    kind = data[pos + 4:pos + 8]
    if not all(65 <= c <= 90 or 97 <= c <= 122 for c in kind):
        _bad("Неверное имя блока PNG.")
    payload = data[pos + 8:pos + 8 + size]
    crc = struct.unpack(">I", data[pos + 8 + size:pos + 12 + size])[0]
    if (zlib.crc32(kind + payload) & 0xffffffff) != crc:
        _bad("Неверная сумма блока PNG.")
    return kind, payload, pos + 12 + size


def _chunks(data):
    if not data.startswith(PNG_SIGNATURE):
        _bad("Неверная подпись PNG.")
    pos, header, palette, transparency = 8, None, None, None
    idat, idat_seen, idat_closed, ended = [], False, False, False
    while pos < len(data):
        kind, payload, pos = _chunk(data, pos)
        if header is None and kind != b"IHDR":
            _bad("Первый блок должен быть IHDR.")
        if kind == b"IHDR":
            if header is not None or len(payload) != 13:
                _bad("Неверный или повторный IHDR.")
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"PLTE":
            if palette is not None or idat_seen or not payload or len(payload) % 3:
                _bad("Неверная палитра PNG.")
            if len(payload) > 768:
                _bad("Слишком большая палитра PNG.")
            palette = [tuple(payload[i:i + 3]) for i in range(0, len(payload), 3)]
        elif kind == b"tRNS":
            if transparency is not None or idat_seen:
                _bad("Неверный или повторный tRNS.")
            transparency = payload
        elif kind == b"IDAT":
            if idat_closed:
                _bad("Блоки IDAT должны идти подряд.")
            idat_seen = True
            idat.append(payload)
        elif kind == b"IEND":
            if payload or not idat_seen or pos != len(data):
                _bad("Неверный конец PNG.")
            ended = True
            break
        elif not kind[0] & 0x20:
            _bad("Неизвестный обязательный блок PNG.")
        if idat_seen and kind != b"IDAT":
            idat_closed = True
    if not ended or header is None:
        _bad("Нет IHDR или IEND.")
    return header, palette, transparency, b"".join(idat)

def _header(header):
    width, height, depth, color, compression, filtering, interlace = header
    if not width or not height or width > 0x7fffffff or height > 0x7fffffff:
        _bad("Неверный размер PNG.")
    if depth != 8 or color not in _CHANNELS:
        raise ChevronError("unsupported_format", detail="Поддерживаются 8-битные PNG 0/2/3/4/6.")
    if compression or filtering or interlace:
        _bad("Неподдерживаемое сжатие, фильтр или чересстрочность PNG.")
    return width, height, color, _CHANNELS[color]


def _inflate(data, expected):
    if expected >= sys.maxsize:
        _bad("Слишком большой PNG.")
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(data, expected + 1)
    except zlib.error as exc:
        _bad(f"Неверный zlib: {exc}")
    if (len(raw) != expected or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail):
        _bad("Неверная длина данных PNG.")
    return raw


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def _unfilter(raw, width, height, bpp):
    stride = width * bpp
    previous = bytearray(stride)
    rows = []
    for y in range(height):
        offset = y * (stride + 1)
        kind = raw[offset]
        if kind > 4:
            _bad("Неизвестный фильтр PNG.")
        row = bytearray(raw[offset + 1:offset + 1 + stride])
        for i in range(stride):
            left = row[i - bpp] if i >= bpp else 0
            up = previous[i]
            corner = previous[i - bpp] if i >= bpp else 0
            if kind == 1:
                value = left
            elif kind == 2:
                value = up
            elif kind == 3:
                value = (left + up) // 2
            elif kind == 4:
                value = _paeth(left, up, corner)
            else:
                value = 0
            row[i] = (row[i] + value) & 255
        rows.append(row)
        previous = row
    return rows


def _transparent(color, value, palette):
    if value is None:
        return None
    if color == 0 and len(value) == 2:
        key = struct.unpack(">H", value)[0]
        if key <= 255:
            return key
    if color == 2 and len(value) == 6:
        key = struct.unpack(">HHH", value)
        if all(part <= 255 for part in key):
            return key
    if color == 3 and palette is not None and len(value) <= len(palette):
        return value
    _bad("Неверный tRNS для типа PNG.")


def _raster(rows, width, height, color, channels, palette, transparent):
    rgb = bytearray(width * height * 3)
    alpha = bytearray([255]) * (width * height)
    for y, row in enumerate(rows):
        for x in range(width):
            index = y * width + x
            pos = x * channels
            if color == 0:
                value = row[pos]
                pixel = (value, value, value)
                if transparent == value:
                    alpha[index] = 0
            elif color == 2:
                pixel = tuple(row[pos:pos + 3])
                if transparent == pixel:
                    alpha[index] = 0
            elif color == 3:
                value = row[pos]
                if value >= len(palette):
                    _bad("Индекс палитры вне диапазона.")
                pixel = palette[value]
                if transparent is not None and value < len(transparent):
                    alpha[index] = transparent[value]
            elif color == 4:
                value = row[pos]
                pixel = (value, value, value)
                alpha[index] = row[pos + 1]
            else:
                pixel = tuple(row[pos:pos + 3])
                alpha[index] = row[pos + 3]
            rgb[index * 3:index * 3 + 3] = bytes(pixel)
    return Raster(width, height, rgb, alpha)


def decode_png(value):
    """Прочитать PNG из байтов, пути или файла и вернуть Raster."""
    data = _data(value)
    header, palette, transparency, compressed = _chunks(data)
    width, height, color, channels = _header(header)
    if color == 3 and palette is None:
        _bad("Для PNG с палитрой нужен PLTE.")
    if palette is not None and color in (0, 4):
        _bad("PLTE запрещён для этого типа PNG.")
    transparent = _transparent(color, transparency, palette)
    expected = height * (width * channels + 1)
    rows = _unfilter(_inflate(compressed, expected), width, height, channels)
    return _raster(rows, width, height, color, channels, palette, transparent)


def run(value):
    """Проверочный вход пуст: вернуть None; иначе прочитать PNG."""
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return value if isinstance(value, Raster) else decode_png(value)


decode = decode_png
read_png = decode_png
decode_png_bytes = decode_png
__all__ = ["PNG_SIGNATURE", "decode_png", "decode", "read_png", "decode_png_bytes", "run"]
