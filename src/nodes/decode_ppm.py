"""Чтение PPM P3/P6, включая 16-битные значения."""

from pathlib import Path

from src.errors import ChevronError
from src.raster import Raster

_WHITESPACE = b" \t\r\n\v\f"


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
    _bad("Нужны байты PPM или путь к файлу.")


def _token(data, pos):
    while pos < len(data):
        if data[pos] in _WHITESPACE:
            pos += 1
        elif data[pos] == 35:
            while pos < len(data) and data[pos] not in b"\r\n":
                pos += 1
        else:
            break
    start = pos
    while pos < len(data) and data[pos] not in _WHITESPACE and data[pos] != 35:
        pos += 1
    return data[start:pos], pos


def _integer(token, name):
    if not token or not token.isdigit():
        _bad(f"Неверное число {name} в PPM.")
    return int(token)


def _header(data):
    magic, pos = _token(data, 0)
    if magic not in (b"P3", b"P6"):
        _bad("Неверная подпись PPM.")
    width, pos = _token(data, pos)
    height, pos = _token(data, pos)
    maximum, pos = _token(data, pos)
    width = _integer(width, "ширины")
    height = _integer(height, "высоты")
    maximum = _integer(maximum, "максимума")
    if width <= 0 or height <= 0 or not 1 <= maximum <= 65535:
        _bad("Неверный размер или максимум PPM.")
    return magic, width, height, maximum, pos


def _scale(value, maximum):
    if not 0 <= value <= maximum:
        _bad("Значение пикселя вне диапазона PPM.")
    return (value * 255 + maximum // 2) // maximum


def _p3(data, pos, count, maximum):
    rgb = bytearray(count)
    for index in range(count):
        token, pos = _token(data, pos)
        rgb[index] = _scale(_integer(token, "пикселя"), maximum)
    extra, _ = _token(data, pos)
    if extra:
        _bad("Лишние данные PPM P3.")
    return rgb


def _p6(data, pos, count, maximum):
    if pos >= len(data) or data[pos] not in _WHITESPACE:
        _bad("Нет разделителя перед пикселями P6.")
    if data[pos:pos + 2] == b"\r\n":
        pos += 2
    else:
        pos += 1
    size = 1 if maximum < 256 else 2
    expected = count * size
    if len(data) - pos < expected:
        _bad("Неполные пиксели PPM P6.")
    if data[pos + expected:].strip(_WHITESPACE):
        _bad("Лишние данные PPM P6.")
    raw = data[pos:pos + expected]
    if size == 1:
        return bytearray(_scale(value, maximum) for value in raw)
    rgb = bytearray(count)
    for index in range(count):
        value = (raw[index * 2] << 8) | raw[index * 2 + 1]
        rgb[index] = _scale(value, maximum)
    return rgb


def decode_ppm(value):
    """Прочитать P3/P6 из байтов, пути или файла и вернуть Raster."""
    data = _data(value)
    magic, width, height, maximum, pos = _header(data)
    count = width * height * 3
    rgb = _p3(data, pos, count, maximum) if magic == b"P3" else _p6(data, pos, count, maximum)
    return Raster(width, height, rgb)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return value if isinstance(value, Raster) else decode_ppm(value)


decode = decode_ppm
read_ppm = decode_ppm
decode_ppm_bytes = decode_ppm
__all__ = ["decode_ppm", "decode", "read_ppm", "decode_ppm_bytes", "run"]
