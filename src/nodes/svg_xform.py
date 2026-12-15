"""Преобразования SVG: матрица, перенос, масштаб, поворот и наклон."""

import math
import re

from src.errors import ChevronError

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_TRANSFORM = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")


def _bad(detail):
    raise ChevronError("invalid_params", detail=detail)


def multiply(a, b):
    """Составить матрицы: сначала b, затем a."""
    return (a[0]*b[0] + a[2]*b[1], a[1]*b[0] + a[3]*b[1],
            a[0]*b[2] + a[2]*b[3], a[1]*b[2] + a[3]*b[3],
            a[0]*b[4] + a[2]*b[5] + a[4], a[1]*b[4] + a[3]*b[5] + a[5])


def apply_transform(matrix, x, y):
    a, b, c, d, e, f = matrix
    return a*x + c*y + e, b*x + d*y + f


def _numbers(text):
    values = [float(value) for value in _NUMBER.findall(text)]
    if not all(math.isfinite(value) for value in values):
        _bad("Преобразование SVG содержит неверное число.")
    rest = _NUMBER.sub("", text)
    if rest.replace(",", "").strip():
        _bad("Неверные числа преобразования SVG.")
    return values


def _matrix(name, values):
    if name == "matrix" and len(values) == 6:
        return tuple(values)
    if name == "translate" and len(values) in (1, 2):
        return 1, 0, 0, 1, values[0], values[1] if len(values) == 2 else 0
    if name == "scale" and len(values) in (1, 2):
        return values[0], 0, 0, values[1] if len(values) == 2 else values[0], 0, 0
    if name == "rotate" and len(values) in (1, 3):
        angle = math.radians(values[0])
        cs, sn = math.cos(angle), math.sin(angle)
        matrix = (cs, sn, -sn, cs, 0, 0)
        if len(values) == 3:
            x, y = values[1:]
            matrix = multiply((1, 0, 0, 1, x, y), multiply(matrix, (1, 0, 0, 1, -x, -y)))
        return matrix
    if name == "skewX" and len(values) == 1:
        return 1, 0, math.tan(math.radians(values[0])), 1, 0, 0
    if name == "skewY" and len(values) == 1:
        return 1, math.tan(math.radians(values[0])), 0, 1, 0, 0
    _bad(f"Неверное преобразование SVG: {name}.")


def parse_transform(text):
    if not text or text.strip() == "none":
        return IDENTITY
    result, pos = IDENTITY, 0
    for match in _TRANSFORM.finditer(text):
        if text[pos:match.start()].replace(",", "").strip():
            _bad("Неверная запись преобразования SVG.")
        result = multiply(result, _matrix(match.group(1), _numbers(match.group(2))))
        pos = match.end()
    if text[pos:].replace(",", "").strip() or pos == 0:
        _bad("Неверная запись преобразования SVG.")
    return result


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return parse_transform(value) if isinstance(value, str) else value


__all__ = ["IDENTITY", "multiply", "apply_transform", "parse_transform", "run"]
