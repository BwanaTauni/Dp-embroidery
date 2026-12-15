"""Шевронная гладь (chevron_satin) движка Chevron Stitch Renderer: раскладка.

Стежки укладываются рядами; ось ряда — ломаная «шеврон» с периодом period
и размахом amplitude. Угол angle_deg поворачивает рисунок вокруг центра кадра.
    wave(x) = amplitude * (1 - |2 * frac(x / period) - 1|)
Ряды идут по вертикали через row_gap = thickness * (1 + gap_thread).
Стежки в ряду длиной stitch_len = period / STITCHES_PER_PERIOD идут подряд
по горизонтали; соседние ряды сдвинуты на полшага (шахматка). Смещение от
оси стежка переводится в перпендикулярное умножением на косинус наклона.

Для точки (x, y) внутри кадра sample_at даёт образец Sample: u — вдоль
стежка (-1..1), v_px — смещение от оси стежка в пикселях, k1 и k2 — целые
ключи зерна (волокно и стежок), extra = 1.0. Точка вне кадра — None.

Класс ChevronSatinFill (name = "chevron_satin", samples(request, layout))
регистрируется в реестре fills при импорте модуля. layout — словарь из
describe(...). Отказы: нулевой или отрицательный шаг (period, row_gap,
stitch_len) — params.range; неизвестная заливка — params.unknown.

Приём стенда: run(data) — конверт {"node": "fill_chevron", "width": W,
"height": H, "period": P, "amplitude": A, "points": [[x, y], ...]} ->
сводка JSON; чужие данные насквозь.
"""
from __future__ import annotations

import hashlib
import json
import math

from src.errors import EXIT_OK, ChevronError
import src.nodes.fills as fills
from src.nodes.fills import Sample

NODE = "fill_chevron"
STITCHES_PER_PERIOD = 4
DEFAULT_PERIOD = 32.0
DEFAULT_THICKNESS = 3.0
DEFAULT_GAP = 0.34


def _positive(value, name):
    """Число (не bool) строго больше нуля; иначе params.range."""
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(float(value)) or float(value) <= 0):
        raise ChevronError("params.range", f"нулевой или плохой шаг {name}={value!r}")
    return float(value)


def describe(width, height, thickness=DEFAULT_THICKNESS, period=DEFAULT_PERIOD,
             amplitude=None, gap_thread=DEFAULT_GAP, angle_deg=0.0):
    """Раскладка заливки на кадр width x height -> словарь layout."""
    if type(width) is not int or type(height) is not int or width < 1 or height < 1:
        raise ChevronError("params.range", f"кадр {width!r}x{height!r}")
    thickness = _positive(thickness, "thickness")
    period = _positive(period, "period")
    if amplitude is None:
        amp = period / 4.0
    else:
        if (isinstance(amplitude, bool) or not isinstance(amplitude, (int, float))
                or not math.isfinite(float(amplitude)) or float(amplitude) < 0):
            raise ChevronError("params.range", f"amplitude={amplitude!r}")
        amp = float(amplitude)
    if (isinstance(gap_thread, bool) or not isinstance(gap_thread, (int, float))
            or float(gap_thread) < 0):
        raise ChevronError("params.range", f"gap_thread={gap_thread!r}")
    if (isinstance(angle_deg, bool) or not isinstance(angle_deg, (int, float))
            or not math.isfinite(float(angle_deg)) or not 0 <= angle_deg <= 180):
        raise ChevronError("params.range", f"angle_deg={angle_deg!r}")
    row_gap = _positive(thickness * (1.0 + float(gap_thread)), "row_gap")
    stitch_len = _positive(period / STITCHES_PER_PERIOD, "stitch_len")
    return {"width": width, "height": height, "thickness": thickness,
            "period": period, "amplitude": amp, "row_gap": row_gap,
            "stitch_len": stitch_len,
            "cos": period / math.hypot(period, 2.0 * amp),
            "angle_deg": float(angle_deg),
            "angle_cos": math.cos(math.radians(angle_deg)),
            "angle_sin": math.sin(math.radians(angle_deg))}


def wave_at(x, layout):
    """Высота ломаной «шеврон» в точке x."""
    per = layout["period"]
    t = (float(x) / per) % 1.0
    return layout["amplitude"] * (1.0 - abs(2.0 * t - 1.0))


def sample_at(x, y, layout):
    """Точка кадра (x, y) -> Sample стежка или None (вне кадра)."""
    if not (0.0 <= x < layout["width"] and 0.0 <= y < layout["height"]):
        return None
    angle = layout.get("angle_deg", 0.0)
    if angle:
        c, s = layout["angle_cos"], layout["angle_sin"]
        dx, dy = x - layout["width"] / 2.0, y - layout["height"] / 2.0
        x = c * dx + s * dy + layout["width"] / 2.0
        y = -s * dx + c * dy + layout["height"] / 2.0
    yy = float(y) - wave_at(x, layout)
    row_gap = layout["row_gap"]
    row = int(math.floor(yy / row_gap))
    v = yy - (row + 0.5) * row_gap
    sl = layout["stitch_len"]
    sx = float(x) / sl + (row & 1) * 0.5
    j = int(math.floor(sx))
    u = 2.0 * (sx - j) - 1.0
    v_px = v * layout["cos"]
    k1 = (row * 2017 + j * 131) & 0x7FFFFF
    k2 = ((row & 0xFF) << 16) ^ (j & 0xFFFF)
    return Sample(u, v_px, k1, k2, 1.0)


class ChevronSatinFill:
    """Стратегия «шевронная гладь»: точки запроса -> образцы стежка."""

    name = "chevron_satin"

    def samples(self, request, layout):
        """request["points"] — точки кадра; -> список Sample|None по порядку."""
        if not isinstance(request, dict) or not isinstance(layout, dict):
            raise ChevronError("params.invalid", "нет request или layout")
        points = request.get("points") or []
        if not isinstance(points, (list, tuple)):
            raise ChevronError("params.invalid", "points должен быть списком")
        out = []
        for pt in points:
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise ChevronError("params.invalid", f"точка {pt!r}")
            out.append(sample_at(float(pt[0]), float(pt[1]), layout))
        return out


if ChevronSatinFill.name not in fills.names():
    fills.register(ChevronSatinFill.name, ChevronSatinFill)


def run(data):
    """Приём стенда: конверт {"node": "fill_chevron", ...} -> сводка JSON."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    layout = describe(obj.get("width", 8), obj.get("height", 8),
                      obj.get("thickness", DEFAULT_THICKNESS),
                      obj.get("period", DEFAULT_PERIOD), obj.get("amplitude"),
                      obj.get("gap_thread", DEFAULT_GAP))
    pts = obj.get("points") or []
    sam = fills.get(ChevronSatinFill.name)().samples({"points": pts}, layout)
    parts, covered = [], 0
    for s in sam:
        if s is None:
            parts.append("none")
            continue
        covered += 1
        parts.append("%.6f,%.6f,%d,%d" % (s.u, s.v_px, s.k1, s.k2))
    summary = {"node": NODE, "count": len(sam), "covered": covered,
               "row_gap": round(layout["row_gap"], 6),
               "stitch_len": round(layout["stitch_len"], 6),
               "digest": hashlib.sha256(";".join(parts).encode()).hexdigest()}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: шеврон, ряды, шахматка, угол 0, отказы, реестр."""
    lay, flat = describe(64, 64), describe(64, 64, amplitude=0.0)
    s0, s_top = sample_at(16.0, 0.0, lay), sample_at(16.0, 0.5, lay)
    s1, s_zero = sample_at(16.5, 0.5, lay), sample_at(0.0, 0.0, lay)
    oob = sample_at(64.0, 3.0, lay)
    sf = sample_at(16.0, 0.0, flat)
    env = json.dumps({"node": NODE, "width": 8, "height": 4,
                      "points": [[1.0, 1.0], [20.0, 1.0]]}).encode("utf-8")
    out = json.loads(run(env).decode("utf-8"))
    bad = [(describe, (8, 8), {"period": 0}), (describe, (8, 8), {"thickness": 0}),
           (describe, (8, 8), {"gap_thread": -1}), (describe, (0, 8), {}),
           (describe, (8, 8), {"amplitude": -1}), (describe, (8, 8), {"period": True}),
           (fills.get, ("нет_такой",), {})]
    checks = [
        lay["row_gap"] == 3.0 * 1.34 and lay["stitch_len"] == 8.0
        and lay["amplitude"] == 8.0 and abs(lay["cos"] - 0.894427) < 1e-5,
        [wave_at(x, lay) for x in (0.0, 16.0, 32.0, 48.0)] == [0.0, 8.0, 0.0, 8.0],
        s0 is not None and -1.0 <= s0.u <= 1.0 and s_top is not None
        and s_top.v_px != s0.v_px and s1.u != s0.u,
        s1.k1 == s0.k1 and s1.k2 == s0.k2 and s0.k2 == 0xFE0002
        and s_zero.k1 == 0 and s_zero.k2 == 0 and s0.k1 == 0x7FF144,
        oob is None and s_zero is not None and s_zero.u == -1.0,
        abs(sf.v_px + 0.5 * flat["row_gap"]) < 1e-9 and sf.u == -1.0
        and flat["cos"] == 1.0 and wave_at(16.0, flat) == 0.0,
        isinstance(s0, Sample) and tuple(s0)[4] == 1.0,
        "chevron_satin" in fills.names()
        and fills.get("chevron_satin") is ChevronSatinFill
        and ChevronSatinFill().samples({"points": [(16.0, 0.0)]}, lay) == [s0],
        out["node"] == NODE and out["count"] == 2 and out["covered"] == 1
        and run(b"x") == b"x",
        all(_raises("params.unknown" if f is fills.get else "params.range",
                    lambda f=f, a=a, kw=kw: f(*a, **kw)) for f, a, kw in bad),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка fill_chevron: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
