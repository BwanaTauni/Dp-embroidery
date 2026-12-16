"""Разбор строки пути d (SVG) движка Chevron Stitch Renderer.

Команды M/m L/l H/h V/v C/c S/s Q/q T/t A/a Z/z — абсолютные и относительные;
кривые дают точки полилинии (кубическая 16 шагов, квадратичная 12), дуга —
svg_arc. Повтор аргументов без буквы допустим (после M/m — как L/l).
После Z текущая точка — начало подпути; путь с рисующей команды обязан
начинаться с M/m; неизвестная буква и битое число — отказ data.corrupt.
Результат: [{"closed": bool, "points": [(x, y)]}].
Приём стенда: run(data) — конверт {"node": "svg_path", "d": "..."} ->
сводка JSON; чужие данные проходят насквозь.
"""
from __future__ import annotations

import hashlib
import json
import re

from src.errors import EXIT_OK, ChevronError
from src.nodes.svg_arc import arc_to_points

NODE = "svg_path"
CMDS = set("MmLlHhVvCcSsQqTtAaZz")
NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
CUBIC_STEPS, QUAD_STEPS, SKIP = 16, 12, " \t\r\n,"

def _skip(s, i):
    """Пропуск пробелов/запятых."""
    while i < len(s) and s[i] in SKIP:
        i += 1
    return i

def _num(s, i):
    """Число с позиции i -> (значение, позиция)."""
    i = _skip(s, i)
    m = NUM_RE.match(s, i)
    if not m:
        raise ChevronError("data.corrupt", f"битое число в позиции {i}")
    return float(m.group(0)), m.end()

def _flag(s, i):
    """Флаг дуги 0/1 -> (значение, позиция)."""
    i = _skip(s, i)
    if i >= len(s) or s[i] not in "01":
        raise ChevronError("data.corrupt", f"флаг дуги в позиции {i}")
    return int(s[i]), i + 1

def _pair(s, i, rel, x, y):
    """Пара координат (абсолютная или относительная)."""
    ax, i = _num(s, i)
    ay, i = _num(s, i)
    return ((x + ax, y + ay) if rel else (ax, ay)), i

def _bezier(points, steps):
    """Точки Безье (без начальной, конец включён)."""
    n, out = len(points), []
    for k in range(1, steps + 1):
        t = k / steps
        mt = 1.0 - t
        w = ((mt * mt * mt, 3 * mt * mt * t, 3 * mt * t * t, t * t * t)
             if n == 4 else (mt * mt, 2 * mt * t, t * t))
        out.append((sum(w[j] * points[j][0] for j in range(n)),
                    sum(w[j] * points[j][1] for j in range(n))))
    return out

def _refl(ctrl, x, y, on):
    """Отражение контрольной точки, если on."""
    return (2.0 * x - ctrl[0], 2.0 * y - ctrl[1]) if on and ctrl else (x, y)

def _seg_move(d, i, cmd, st):
    """M/m: новая точка; прошлый набор — подпуть."""
    (nx, ny), i = _pair(d, i, cmd.islower(), st["x"], st["y"])
    if st["pts"]:
        st["subs"].append({"closed": False, "points": st["pts"]})
    st.update(x=nx, y=ny, sx=nx, sy=ny, ctrl=None, prev=cmd, pts=[(nx, ny)])
    return i

def _seg_xy(d, i, cmd, st):
    """L/l, H/h, V/v: прямой отрезок."""
    c, rel, x, y = cmd.upper(), cmd.islower(), st["x"], st["y"]
    if c == "L":
        (nx, ny), i = _pair(d, i, rel, x, y)
    else:
        v, i = _num(d, i)
        nx, ny = ((x + v if rel else v), y) if c == "H" else (x, (y + v if rel else v))
    st["pts"].append((nx, ny))
    st.update(x=nx, y=ny, ctrl=None, prev=cmd)
    return i

def _seg_curve(d, i, cmd, st):
    """C/c, S/s, Q/q, T/t: кривая (у S/T отражение)."""
    c, rel, x, y = cmd.upper(), cmd.islower(), st["x"], st["y"]
    if c in "CS":
        if c == "C":
            (x1, y1), i = _pair(d, i, rel, x, y)
        else:
            x1, y1 = _refl(st["ctrl"], x, y, st["prev"] in "CcSs")
        (x2, y2), i = _pair(d, i, rel, x, y)
        (nx, ny), i = _pair(d, i, rel, x, y)
        st["pts"].extend(_bezier(((x, y), (x1, y1), (x2, y2), (nx, ny)),
                                 CUBIC_STEPS))
        st.update(x=nx, y=ny, ctrl=(x2, y2), prev=cmd)
        return i
    if c == "Q":
        (x1, y1), i = _pair(d, i, rel, x, y)
    else:
        x1, y1 = _refl(st["ctrl"], x, y, st["prev"] in "QqTt")
    (nx, ny), i = _pair(d, i, rel, x, y)
    st["pts"].extend(_bezier(((x, y), (x1, y1), (nx, ny)), QUAD_STEPS))
    st.update(x=nx, y=ny, ctrl=(x1, y1), prev=cmd)
    return i

def _seg_arc(d, i, cmd, st):
    """A/a: дуга (rx ry поворот флаг флаг конец)."""
    rel, x, y = cmd.islower(), st["x"], st["y"]
    rx, i = _num(d, i)
    ry, i = _num(d, i)
    rot, i = _num(d, i)
    large, i = _flag(d, i)
    sweep, i = _flag(d, i)
    (nx, ny), i = _pair(d, i, rel, x, y)
    st["pts"].extend(arc_to_points(x, y, rx, ry, rot, large, sweep, nx, ny))
    st.update(x=nx, y=ny, ctrl=None, prev=cmd)
    return i

def _command(d, i, cmd, st):
    """Один набор аргументов cmd -> (команда, позиция)."""
    if cmd in "Mm":
        return ("L" if cmd == "M" else "l"), _seg_move(d, i, cmd, st)
    if cmd in "LlHhVv":
        return cmd, _seg_xy(d, i, cmd, st)
    if cmd in "CcSsQqTt":
        return cmd, _seg_curve(d, i, cmd, st)
    return cmd, _seg_arc(d, i, cmd, st)

def _close(st):
    """Z: закрыть подпуть, вернуться в начало."""
    if st["pts"]:
        st["subs"].append({"closed": True, "points": st["pts"]})
    st.update(pts=[], x=st["sx"], y=st["sy"], ctrl=None, prev="Z")

def parse_path(d):
    """Строка пути d -> список подпутей {closed, points}."""
    if not isinstance(d, str):
        raise ChevronError("data.corrupt", "путь d обязан быть строкой")
    st = {"x": 0.0, "y": 0.0, "sx": 0.0, "sy": 0.0, "ctrl": None, "prev": "",
          "pts": [], "subs": []}
    i, cmd, seen = 0, None, False
    while _skip(d, i) < len(d):
        i = _skip(d, i)
        ch = d[i]
        if ch in CMDS:
            cmd, i = ch, i + 1
        elif ch.isalpha():
            raise ChevronError("data.corrupt", f"неизвестная команда: {ch!r}")
        elif cmd is None:
            raise ChevronError("data.corrupt", f"путь начинается не с команды: {ch!r}")
        if cmd in "Zz":
            if ch in "Zz":
                _close(st)
                continue
            raise ChevronError("data.corrupt", "после Z ждётся новая команда")
        if not seen and cmd not in "Mm":
            raise ChevronError("data.corrupt", "путь обязан начинаться с M/m")
        seen = True
        if not st["pts"] and st["prev"] == "Z" and cmd not in "Mm":
            st["pts"] = [(st["sx"], st["sy"])]
        cmd, i = _command(d, i, cmd, st)
    if st["pts"]:
        st["subs"].append({"closed": False, "points": st["pts"]})
    return st["subs"]

def path_digest(subpaths):
    """Отпечаток пути: sha256 ровного JSON с округлением до 6."""
    data = [{"closed": s["closed"],
             "points": [[round(px, 6), round(py, 6)] for px, py in s["points"]]}
            for s in subpaths]
    text = json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def _envelope(data):
    """Конверт узла -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None

def run(data):
    """Приём стенда: конверт -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    subs = parse_path(obj.get("d"))
    summary = {"node": NODE, "subpaths": len(subs),
               "closed": sum(1 for s in subs if s["closed"]),
               "points": sum(len(s["points"]) for s in subs),
               "digest": path_digest(subs)}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")

def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False

def _r(sub):
    """Точки подпути, округлённые до 6 знаков (для сверки)."""
    return [tuple(round(v, 6) for v in p) for p in sub["points"]]

def selftest():
    """Самопроверка: команды, относительные, дуги, отказы."""
    sq = parse_path("M0 0 L10 0 L10 10 Z")
    rel = parse_path("m1 1 l2 0 0 2 z")
    hv = parse_path("M0 0 H10 V5 h-5 v-5")
    cub, sm = parse_path("M0 0 C0 10 10 10 10 0"), parse_path("M0 0 S5 5 10 0")
    qu, arc = parse_path("M0 0 Q5 10 10 0 T20 0"), parse_path("M0 0 A10 10 0 0 1 20 0")
    aft, two = parse_path("M0 0 L5 5 Z L10 0"), parse_path("M0 0 L1 0 Z M2 2 L3 2")
    env = json.dumps({"node": NODE, "d": "M0 0 L10 0 L10 10 Z"})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    bad = ("L0 0", "M0 0 X", "M0 0 L", "M0 0 Z 5 5", "M0 0 A10 10 0 2 1 20 0")
    checks = [
        len(sq) == 1 and sq[0]["closed"] and len(sq[0]["points"]) == 3,
        _r(rel[0])[-1] == (3.0, 3.0) and rel[0]["closed"],
        _r(hv[0]) == [(0.0, 0.0), (10.0, 0.0), (10.0, 5.0), (5.0, 5.0), (5.0, 0.0)],
        len(cub[0]["points"]) == 1 + CUBIC_STEPS and _r(cub[0])[-1] == (10.0, 0.0),
        len(sm[0]["points"]) == 1 + CUBIC_STEPS and _r(sm[0])[-1] == (10.0, 0.0),
        len(qu[0]["points"]) == 1 + 2 * QUAD_STEPS and _r(qu[0])[-1] == (20.0, 0.0),
        _r(arc[0])[-1] == (20.0, 0.0) and len(arc[0]["points"]) > 10,
        len(aft) == 2 and aft[0]["closed"] and not aft[1]["closed"]
        and _r(aft[1])[0] == (0.0, 0.0),
        len(two) == 2 and two[0]["closed"] and len(two[1]["points"]) == 2,
        parse_path("") == [] and len(parse_path("M0 0")) == 1,
        summary == {"node": NODE, "subpaths": 1, "closed": 1, "points": 3,
                    "digest": path_digest(sq)},
        run(b"\x01\x02") == b"\x01\x02",
        run(b'{"node": "svg_arc"}') == b'{"node": "svg_arc"}',
        all(_raises("data.corrupt", lambda x=x: parse_path(x)) for x in bad),
        _raises("data.corrupt", lambda: parse_path(None)),
        _raises("data.corrupt", lambda: run(b'{"node": "svg_path"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка svg_path: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20

if __name__ == "__main__":
    raise SystemExit(selftest())
