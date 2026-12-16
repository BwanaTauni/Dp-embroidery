"""Эллиптическая дуга A пути SVG для движка Chevron Stitch Renderer.

Перевод дуги (rx, ry, поворот, флаги large-arc и sweep, конец) в точки
полилинии по спецификации SVG (приложение F.6.5–F.6.6): центр эллипса,
начальный угол, размах; шаг ~11.25 градуса (не меньше 4 шагов).
Нулевой радиус — прямая к концу; совпадающие начало и конец — пустая дуга;
слишком малые радиусы увеличиваются (масштаб корнем); отрицательные радиусы
берутся по модулю. Флаги обязаны быть 0 или 1 (иначе data.corrupt).

Приём стенда: run(data) принимает конверт
{"node": "svg_arc", "args": [x1, y1, rx, ry, phi, large, sweep, x2, y2]}
и отдаёт ровный JSON; чужие данные проходят насквозь.
"""
from __future__ import annotations

import json
import math

from src.errors import EXIT_OK, ChevronError

NODE = "svg_arc"
STEP = math.pi / 16          # 11.25 градуса на шаг полилинии
MIN_STEPS = 4


def _vec_angle(ux, uy, vx, vy):
    """Угол от вектора (ux, uy) к (vx, vy) со знаком (от -пи до пи)."""
    return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)


def _rotate(x, y, phi):
    """Поворот точки на угол phi (радианы) вокруг начала координат."""
    c, s = math.cos(phi), math.sin(phi)
    return x * c - y * s, x * s + y * c


def _check_flags(large_arc, sweep):
    """Флаги дуги: только 0 или 1, иначе отказ data.corrupt."""
    for flag in (large_arc, sweep):
        if flag not in (0, 1) or isinstance(flag, bool):
            raise ChevronError("data.corrupt", f"флаг дуги {flag!r} (нужно 0 или 1)")


def _center(x1, y1, rx, ry, phi, large_arc, sweep, x2, y2):
    """Центр эллипса и углы (theta, delta) по спецификации SVG."""
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p, y1p = _rotate(dx, dy, -phi)
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        scale = math.sqrt(lam)
        rx, ry = rx * scale, ry * scale
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = 0.0 if den == 0 else math.sqrt(max(0.0, num / den))
    if large_arc == sweep:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    ox, oy = _rotate(cxp, cyp, phi)
    cx, cy = ox + (x1 + x2) / 2.0, oy + (y1 + y2) / 2.0
    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta = _vec_angle(1.0, 0.0, ux, uy)
    delta = _vec_angle(ux, uy, vx, vy)
    if not sweep and delta > 0:
        delta -= 2.0 * math.pi
    elif sweep and delta < 0:
        delta += 2.0 * math.pi
    return cx, cy, rx, ry, theta, delta


def arc_to_points(x1, y1, rx, ry, phi_deg, large_arc, sweep, x2, y2):
    """Точки дуги от старта до конца (старт не дублируется, конец включён)."""
    _check_flags(large_arc, sweep)
    vals = [x1, y1, rx, ry, phi_deg, x2, y2]
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) for v in vals):
        raise ChevronError("data.corrupt", "аргументы дуги обязаны быть числами")
    rx, ry = abs(float(rx)), abs(float(ry))
    if rx == 0.0 or ry == 0.0:
        return [(float(x2), float(y2))]
    if x1 == x2 and y1 == y2:
        return []
    phi = math.radians(phi_deg % 360.0)
    cx, cy, rx, ry, theta, delta = _center(
        float(x1), float(y1), rx, ry, phi, large_arc, sweep, float(x2), float(y2))
    steps = max(MIN_STEPS, int(math.ceil(abs(delta) / STEP)))
    out = []
    for k in range(1, steps + 1):
        t = theta + delta * k / steps
        px, py = _rotate(rx * math.cos(t), ry * math.sin(t), phi)
        out.append((cx + px, cy + py))
    out[-1] = (float(x2), float(y2))
    return out


def arc_points_from_args(args):
    """Аргументы дуги списком из 9 чисел -> точки; ошибки длины/типа."""
    if not isinstance(args, (list, tuple)) or len(args) != 9:
        raise ChevronError("data.corrupt", "дуге нужно ровно 9 аргументов")
    x1, y1, rx, ry, phi, large, sweep, x2, y2 = args
    return arc_to_points(x1, y1, rx, ry, phi, large, sweep, x2, y2)


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с аргументами дуги -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    pts = arc_points_from_args(obj.get("args"))
    summary = {"node": NODE, "count": len(pts),
               "end": [round(pts[-1][0], 6), round(pts[-1][1], 6)] if pts else None}
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def _near(pt, want, tol=1e-6):
    """Точка близка к ожидаемой."""
    return abs(pt[0] - want[0]) <= tol and abs(pt[1] - want[1]) <= tol


def selftest():
    """Самопроверка: полукруг, флаги, нулевой радиус, отказы. -> 0 или 20."""
    half = arc_to_points(0, 0, 10, 10, 0, 0, 1, 20, 0)
    mid = min(half, key=lambda p: abs(p[0] - 10.0) + abs(p[1] + 10.0))
    zero = arc_to_points(0, 0, 0, 5, 0, 0, 1, 7, 3)
    same = arc_to_points(1, 1, 5, 5, 0, 1, 1, 1, 1)
    big = arc_to_points(0, 0, 5, 5, 0, 1, 1, 20, 0)
    env = json.dumps({"node": NODE, "args": [0, 0, 10, 10, 0, 0, 1, 20, 0]})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    checks = [
        _near(half[-1], (20, 0)) and len(half) >= 16,
        abs((mid[0] - 10.0)) < 0.5 and mid[1] < 0,
        _near(zero[0], (7, 3)) and len(zero) == 1,
        same == [],
        _near(big[-1], (20, 0)) and big[0][1] < 0,
        _near(arc_to_points(0, 0, -10, -10, 0, 0, 1, 20, 0)[-1], (20, 0)),
        _near(arc_to_points(0, 0, 10, 5, 90, 0, 0, 0, 20)[-1], (0, 20)),
        summary == {"node": NODE, "count": len(half), "end": [20.0, 0.0]},
        run(b"\x01\x02") == b"\x01\x02",
        run(b'{"node": "svg_path"}') == b'{"node": "svg_path"}',
        _raises("data.corrupt", lambda: arc_to_points(0, 0, 1, 1, 0, 2, 0, 1, 1)),
        _raises("data.corrupt", lambda: arc_to_points(0, 0, 1, 1, 0, True, 0, 1, 1)),
        _raises("data.corrupt", lambda: arc_to_points("a", 0, 1, 1, 0, 0, 0, 1, 1)),
        _raises("data.corrupt", lambda: arc_points_from_args([1, 2, 3])),
        _raises("data.corrupt",
                lambda: run(b'{"node": "svg_arc", "args": [1, 2, 3]}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка svg_arc: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
