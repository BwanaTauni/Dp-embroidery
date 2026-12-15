"""Эллиптические дуги SVG A: перевод в кубические кривые."""

import math

from src.errors import ChevronError


def _bad(detail):
    raise ChevronError("invalid_params", detail=detail)


def _args(args, keywords):
    if keywords:
        if "start" in keywords and "end" in keywords:
            sx, sy = keywords["start"]
            ex, ey = keywords["end"]
            return (sx, sy, keywords["rx"], keywords["ry"],
                    keywords.get("rotation", 0), keywords.get("large_arc", 0),
                    keywords.get("sweep", 1), ex, ey)
        names = ("x0", "y0", "rx", "ry", "rotation", "large_arc", "sweep", "x1", "y1")
        if all(name in keywords for name in names):
            return tuple(keywords[name] for name in names)
        _bad("Неполные параметры дуги.")
    if len(args) == 1 and isinstance(args[0], (tuple, list)):
        args = tuple(args[0])
    if len(args) == 2 and isinstance(args[0], (tuple, list)):
        return (*args[0], *args[1])
    if len(args) == 9:
        return args
    if len(args) == 7 and isinstance(args[0], (tuple, list)):
        if isinstance(args[1], (tuple, list)):
            return (*args[0], *args[2:7], *args[1])
        return (*args[0], *args[1:6], *args[6])
    _bad("Дуга требует 9 чисел или начало, параметры и конец.")


def _values(args, keywords):
    values = tuple(float(value) for value in _args(args, keywords))
    if not all(math.isfinite(value) for value in values):
        _bad("Параметры дуги должны быть конечными.")
    x0, y0, rx, ry, rotation, large, sweep, x1, y1 = values
    if large not in (0, 1) or sweep not in (0, 1):
        _bad("Флаги дуги должны быть 0 или 1.")
    return x0, y0, abs(rx), abs(ry), rotation, int(large), int(sweep), x1, y1


def _center(x0, y0, rx, ry, rotation, large, sweep, x1, y1):
    phi = math.radians(rotation % 360)
    cs, sn = math.cos(phi), math.sin(phi)
    dx, dy = (x0 - x1) / 2, (y0 - y1) / 2
    xp, yp = cs * dx + sn * dy, -sn * dx + cs * dy
    scale = (xp / rx) ** 2 + (yp / ry) ** 2
    if scale > 1:
        scale = math.sqrt(scale)
        rx, ry = rx * scale, ry * scale
    numerator = max(0.0, rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp)
    denominator = rx * rx * yp * yp + ry * ry * xp * xp
    factor = math.sqrt(numerator / denominator) if denominator else 0.0
    if large == sweep:
        factor = -factor
    cxp, cyp = factor * rx * yp / ry, -factor * ry * xp / rx
    cx = cs * cxp - sn * cyp + (x0 + x1) / 2
    cy = sn * cxp + cs * cyp + (y0 + y1) / 2
    ux, uy = (xp - cxp) / rx, (yp - cyp) / ry
    vx, vy = (-xp - cxp) / rx, (-yp - cyp) / ry
    theta = math.atan2(uy, ux)
    delta = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    if sweep and delta < 0:
        delta += 2 * math.pi
    return cx, cy, rx, ry, phi, theta, delta


def _point(center, angle):
    cx, cy, rx, ry, phi = center[:5]
    cs, sn = math.cos(phi), math.sin(phi)
    x, y = rx * math.cos(angle), ry * math.sin(angle)
    return cx + cs * x - sn * y, cy + sn * x + cs * y


def _derivative(center, angle):
    _, _, rx, ry, phi = center[:5]
    cs, sn = math.cos(phi), math.sin(phi)
    x, y = -rx * math.sin(angle), ry * math.cos(angle)
    return cs * x - sn * y, sn * x + cs * y


def arc_to_cubics(*args, **keywords):
    """Вернуть кубики (c1x,c1y,c2x,c2y,x,y); нулевой радиус даёт прямую."""
    x0, y0, rx, ry, rotation, large, sweep, x1, y1 = _values(args, keywords)
    if (x0, y0) == (x1, y1):
        return []
    if not rx or not ry:
        return [(x0 + (x1-x0)/3, y0 + (y1-y0)/3,
                 x0 + 2*(x1-x0)/3, y0 + 2*(y1-y0)/3, x1, y1)]
    center = _center(x0, y0, rx, ry, rotation, large, sweep, x1, y1)
    theta, delta = center[5:7]
    count = max(1, int(math.ceil(abs(delta) / (math.pi / 2))))
    step, result = delta / count, []
    for index in range(count):
        a, b = theta + index * step, theta + (index + 1) * step
        k = 4 / 3 * math.tan((b - a) / 4)
        p0, p1 = _point(center, a), _point(center, b)
        d0, d1 = _derivative(center, a), _derivative(center, b)
        c1 = (p0[0] + k * d0[0], p0[1] + k * d0[1])
        c2 = (p1[0] - k * d1[0], p1[1] - k * d1[1])
        if index == 0:
            p0 = (x0, y0)
        if index == count - 1:
            p1 = (x1, y1)
        result.append((*c1, *c2, *p1))
    return result


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, (tuple, list)):
        return arc_to_cubics(value)
    return None


arc_to_beziers = arc_to_cubics
__all__ = ["arc_to_cubics", "arc_to_beziers", "run"]
