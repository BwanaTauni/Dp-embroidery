"""Преобразования SVG (transform) движка Chevron Stitch Renderer.

Матрица 2D [a, b, c, d, e, f] (как в SVG):
  x' = a*x + c*y + e;  y' = b*x + d*y + f.
Поддерживаются matrix, translate, scale, rotate (с центром), skewX, skewY,
цепочка функций через пробелы и запятые. Углы — в градусах. Разбор
строгий: неизвестная функция или битое число — отказ data.corrupt.
Чужие данные в run() проходят насквозь (шаг-пропуск цепочки стенда).
"""
from __future__ import annotations

import math
import re

from src.errors import EXIT_OK, ChevronError

NODE = "svg_xform"
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
NAME_RE = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")
NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def multiply(m1, m2):
    """Произведение матриц m1 * m2 (сначала применяется m2)."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def apply(m, x, y):
    """Применить матрицу к точке (x, y) -> (x', y')."""
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def apply_points(m, points):
    """Применить матрицу к списку точек."""
    return [apply(m, x, y) for x, y in points]


def viewport_subpaths(subs, sx, sy):
    """Масштабировать координаты подпутей без изменения исходной сцены."""
    matrix = (sx, 0.0, 0.0, sy, 0.0, 0.0)
    return [dict(sub, points=apply_points(matrix, sub["points"])) for sub in subs]


def _nums(text):
    """Все числа из текста аргументов -> список float."""
    toks = text.replace(",", " ").split()
    out = []
    for tok in toks:
        if not NUM_RE.fullmatch(tok):
            raise ChevronError("data.corrupt", f"число не читается: {tok!r}")
        out.append(float(tok))
    return out


def _one_matrix(name, vals):
    """Матрица одной функции преобразования по её аргументам."""
    if name == "matrix":
        if len(vals) != 6:
            raise ChevronError("data.corrupt", "matrix: нужно 6 чисел")
        return tuple(vals)
    if name == "translate":
        if len(vals) not in (1, 2):
            raise ChevronError("data.corrupt", "translate: 1 или 2 числа")
        return (1.0, 0.0, 0.0, 1.0, vals[0], vals[1] if len(vals) == 2 else 0.0)
    if name == "scale":
        if len(vals) not in (1, 2):
            raise ChevronError("data.corrupt", "scale: 1 или 2 числа")
        sy = vals[1] if len(vals) == 2 else vals[0]
        return (vals[0], 0.0, 0.0, sy, 0.0, 0.0)
    if name == "rotate":
        if len(vals) == 1:
            cx = cy = 0.0
        elif len(vals) == 3:
            cx, cy = vals[1], vals[2]
        else:
            raise ChevronError("data.corrupt", "rotate: 1 или 3 числа")
        r = math.radians(vals[0])
        cos, sin = math.cos(r), math.sin(r)
        rot = (cos, sin, -sin, cos, 0.0, 0.0)
        if len(vals) == 1:
            return rot
        return multiply(multiply((1.0, 0.0, 0.0, 1.0, cx, cy), rot),
                        (1.0, 0.0, 0.0, 1.0, -cx, -cy))
    if name == "skewX":
        if len(vals) != 1:
            raise ChevronError("data.corrupt", "skewX: одно число")
        return (1.0, 0.0, math.tan(math.radians(vals[0])), 1.0, 0.0, 0.0)
    if name == "skewY":
        if len(vals) != 1:
            raise ChevronError("data.corrupt", "skewY: одно число")
        return (1.0, math.tan(math.radians(vals[0])), 0.0, 1.0, 0.0, 0.0)
    raise ChevronError("data.corrupt", f"неизвестное преобразование {name!r}")


def parse_transform(text):
    """Строка transform -> матрица [a, b, c, d, e, f]; пусто -> тождество."""
    if text is None:
        return IDENTITY
    text = str(text).strip()
    if not text:
        return IDENTITY
    pos, m, found = 0, IDENTITY, False
    while pos < len(text):
        while pos < len(text) and text[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(text):
            break
        hit = NAME_RE.match(text, pos)
        if not hit:
            raise ChevronError("data.corrupt",
                               f"transform не разбирается: {text[pos:pos + 16]!r}")
        name = hit.group(1)
        if name not in ("matrix", "translate", "scale", "rotate",
                        "skewX", "skewY"):
            raise ChevronError("data.corrupt", f"неизвестное преобразование {name!r}")
        m = multiply(m, _one_matrix(name, _nums(hit.group(2))))
        found = True
        pos = hit.end()
    if not found:
        raise ChevronError("data.corrupt", "transform пуст")
    return m


def numeric(m, digits=6):
    """Матрица с округлёнными до digits числами (для сравнения и отпечатка)."""
    return [round(v, digits) + 0.0 for v in m]


def run(data):
    """Шаг-пропуск в цепочке стенда: чужие данные возвращаются как есть."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("svg_xform: ждётся bytes")
    return bytes(data)


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: функции, цепочки, отказы. -> 0 или 20."""
    tr = parse_transform("translate(10, 20) scale(2)")
    rot = parse_transform("rotate(90)")
    xy = apply(rot, 1.0, 0.0)
    mtx = parse_transform("matrix(1 0 0 1 5 6)")
    checks = [
        numeric(tr) == [2.0, 0.0, 0.0, 2.0, 10.0, 20.0],
        apply(tr, 1.0, 2.0) == (12.0, 24.0),
        abs(xy[0]) < 1e-9 and abs(xy[1] - 1.0) < 1e-9,
        numeric(parse_transform("rotate(90 10 10)")[:4]) == [0.0, 1.0, -1.0, 0.0],
        numeric(mtx) == [1.0, 0.0, 0.0, 1.0, 5.0, 6.0],
        numeric(parse_transform("skewX(45)")[2:3])[0] == 1.0,
        parse_transform("") == IDENTITY and parse_transform(None) == IDENTITY,
        numeric(multiply(IDENTITY, tr)) == numeric(tr),
        apply_points(tr, [(0.0, 0.0), (1.0, 1.0)]) == [(10.0, 20.0), (12.0, 22.0)],
        run(b"abc") == b"abc",
        _raises("data.corrupt", lambda: parse_transform("zoom(2)")),
        _raises("data.corrupt", lambda: parse_transform("translate(x)")),
        _raises("data.corrupt", lambda: parse_transform("scale()")),
        _raises("data.corrupt", lambda: parse_transform("matrix(1 2)")),
        _raises("data.corrupt", lambda: parse_transform("rotate(1 2)")),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка svg_xform: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
