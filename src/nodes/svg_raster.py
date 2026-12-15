"""Растеризация SVG-сцены: построчная заливка, сглаживание 2x2, обводки.

Сцена — из svg_scene.parse_svg. Заливка построчная (scanline): рёбра дают
пересечения со строкой, правило nonzero/evenodd решает, внутри ли отрезок.
Сглаживание 2x2: пиксель проверяется в точках 0.25 и 0.75 по обеим осям,
попаданий 0..4 -> альфа 0..255. Обводка — объединение параллелограммов
отрезков и ромбов вершин (по максимуму). Прозрачности перемножаются,
наложение целочисленное src-over. Итог: Raster с альфа-каналом. run(data) —
конверт {"node": "svg_raster", "svg": "..."} -> сводка; чужие насквозь.
"""
from __future__ import annotations

import json
import math

from src.errors import EXIT_OK, ChevronError
from src.nodes.svg_scene import parse_svg
from src.raster import Raster

NODE = "svg_raster"
RULES = ("nonzero", "evenodd")
SUB = (0.25, 0.75)

def _edges(subs, close=False):
    """Отрезки подпутей -> [(x0, y0, x1, y1)]; close=True замыкает и открытые."""
    out = []
    for s in subs:
        pts = [(float(x), float(y)) for x, y in s["points"]]
        n = len(pts)
        if n < 2:
            continue
        for i in range(n - 1):
            out.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]))
        if s.get("closed") or close:
            out.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1]))
    return out

def _spans(edges, yy, rule):
    """Отрезки [xa, xb) заливки на строке yy по правилу nonzero/evenodd."""
    if rule not in RULES:
        raise ChevronError("data.corrupt", f"правило заливки {rule!r}")
    cr = []
    for x0, y0, x1, y1 in edges:
        if (y0 <= yy < y1) or (y1 <= yy < y0):
            cr.append((x0 + (yy - y0) * (x1 - x0) / (y1 - y0), 1 if y1 > y0 else -1))
    cr.sort()
    out, wind = [], 0
    for k in range(len(cr) - 1):
        wind += cr[k][1]
        inside = wind != 0 if rule == "nonzero" else wind % 2 != 0
        if inside and cr[k + 1][0] > cr[k][0]:
            out.append((cr[k][0], cr[k + 1][0]))
    return out

def _bbox(edges, width, height):
    """Границы в пикселях -> (x0, y0, x1, y1) включительно или None."""
    if not edges:
        return None
    xs = [e[0] for e in edges] + [e[2] for e in edges]
    ys = [e[1] for e in edges] + [e[3] for e in edges]
    x0 = max(0, int(math.floor(min(xs))))
    x1 = min(width - 1, int(math.floor(max(xs))))
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(height - 1, int(math.floor(max(ys))))
    return (x0, y0, x1, y1) if x0 <= x1 and y0 <= y1 else None

def _count(edges, rule, width, box):
    """Покрытие 0..4 на пиксель -> словарь {индекс пикселя: попаданий}."""
    x0, y0, x1, y1 = box
    got = {}
    for y in range(y0, y1 + 1):
        for dy in SUB:
            for xa, xb in _spans(edges, y + dy, rule):
                pa = max(x0, int(math.floor(xa)))
                pb = min(x1, int(math.floor(xb)))
                for px in range(pa, pb + 1):
                    c = (xa <= px + SUB[0] < xb) + (xa <= px + SUB[1] < xb)
                    if c:
                        i = y * width + px
                        got[i] = got.get(i, 0) + c
    return got

def _blend(rast, got, color, opacity):
    """Наложить цвет на растр по покрытию got и прозрачности -> число пикселей."""
    ap = int(round(min(1.0, max(0.0, float(opacity))) * 255))
    if ap <= 0:
        return 0
    r, g, b = color
    n = rast.width * rast.height
    if rast.alpha is None:
        rast.alpha = bytearray([255]) * n
    rgb, al = rast.rgb, rast.alpha
    done = 0
    for i in sorted(got):
        c = min(4, got[i])
        sa = ((c * 255 + 2) // 4 * ap + 127) // 255
        if sa <= 0 or i < 0 or i >= n:
            continue
        j = i * 3
        w = (al[i] * (255 - sa) + 127) // 255
        oa = sa + w
        rgb[j] = (r * sa + rgb[j] * w + oa // 2) // oa
        rgb[j + 1] = (g * sa + rgb[j + 1] * w + oa // 2) // oa
        rgb[j + 2] = (b * sa + rgb[j + 2] * w + oa // 2) // oa
        al[i] = oa
        done += 1
    return done

def _stroke_polys(subs, sw):
    """Обводка -> выпуклые многоугольники: параллелограммы и ромбы вершин."""
    half = float(sw) / 2.0
    polys = []
    for s in subs:
        pts = [(float(x), float(y)) for x, y in s["points"]]
        if len(pts) < 2:
            continue
        segs = list(zip(pts, pts[1:]))
        if s.get("closed"):
            segs.append((pts[-1], pts[0]))
        for (x0, y0), (x1, y1) in segs:
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln <= 0:
                continue
            nx, ny = -dy / ln * half, dx / ln * half
            polys.append([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                          (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])
        for x, y in pts:
            polys.append([(x + half, y), (x, y + half),
                          (x - half, y), (x, y - half)])
    return polys

def _stroke_cov(subs, sw, width, height):
    """Покрытие обводки: объединение многоугольников по максимуму."""
    cov = {}
    for poly in _stroke_polys(subs, sw):
        edges = _edges([{"points": poly, "closed": True}], close=True)
        box = _bbox(edges, width, height)
        if box is None:
            continue
        for i, c in _count(edges, "nonzero", width, box).items():
            if c > cov.get(i, 0):
                cov[i] = c
    return cov

def rasterize_scene(scene, size=None):
    """Сцена svg_scene -> Raster с альфа-каналом; size=(w, h) задаёт холст."""
    try:
        w = max(1, int(math.ceil(float(scene["width"]))))
        h = max(1, int(math.ceil(float(scene["height"]))))
    except (KeyError, TypeError, ValueError) as exc:
        raise ChevronError("data.corrupt", "у сцены нет размеров") from exc
    if size is not None:
        w, h = int(size[0]), int(size[1])
    rast = Raster.blank(w, h)
    for item in scene.get("items", []):
        subs = item.get("subpaths") or []
        op = float(item.get("opacity", 1.0))
        fill = item.get("fill")
        if fill:
            edges = _edges(subs, close=True)
            box = _bbox(edges, w, h)
            if box is not None:
                cov = _count(edges, item.get("fill_rule", "nonzero"), w, box)
                _blend(rast, cov, fill, op * float(item.get("fill_opacity", 1.0)))
        stroke = item.get("stroke")
        sw = float(item.get("stroke_width", 1.0))
        if stroke and sw > 0:
            cov = _stroke_cov(subs, sw, w, h)
            _blend(rast, cov, stroke, op * float(item.get("stroke_opacity", 1.0)))
    return rast

def run(data):
    """Приём стенда: конверт {"node": "svg_raster", "svg": ...} -> сводка JSON."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    rast = rasterize_scene(parse_svg(obj.get("svg")))
    covered = 0 if rast.alpha is None else sum(1 for a in rast.alpha if a)
    summary = {"node": NODE, "width": rast.width, "height": rast.height,
               "covered": covered, "digest": rast.digest()}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")

def _raises(fn):
    """Вызов обязан дать ChevronError."""
    try:
        fn()
    except ChevronError:
        return True
    return False

def selftest():
    """Самопроверка: заливка, evenodd, сглаживание, обводка, прозрачность."""
    sc = lambda w, h, items: {"width": float(w), "height": float(h), "items": items}
    def box(pts, **kw):
        return sc(4, 4, [dict({"fill": [255, 0, 0],
                               "subpaths": [{"closed": True, "points": pts}]}, **kw)])
    r = rasterize_scene(box([(0, 0), (4, 0), (4, 4), (0, 4)]))
    hr = rasterize_scene(box([(0.5, 0), (2, 0), (2, 1), (0.5, 1)], fill=[0, 0, 255]))
    ring = sc(8, 8, [{"fill": [0, 0, 0], "fill_rule": "evenodd", "subpaths": [
        {"closed": True, "points": [(0, 0), (8, 0), (8, 8), (0, 8)]},
        {"closed": True, "points": [(2, 2), (6, 2), (6, 6), (2, 6)]}]}])
    rr = rasterize_scene(ring)
    ring["items"][0]["fill_rule"] = "nonzero"
    nr = rasterize_scene(ring)
    line = {"fill": None, "stroke": [0, 0, 0], "stroke_width": 2.0,
            "subpaths": [{"closed": False, "points": [(2, 5), (8, 5)]}]}
    lr = rasterize_scene(sc(10, 10, [line]))
    orr = rasterize_scene(box([(0, 0), (4, 0), (4, 3.999), (0, 3.999)],
                              fill=[0, 0, 0], fill_opacity=0.5))
    svg = '<svg width="6" height="6"><rect width="3" height="3" fill="red"/></svg>'
    out = json.loads(run(json.dumps({"node": NODE, "svg": svg})
                         .encode("utf-8")).decode("utf-8"))
    checks = [
        r.pixel(1, 1) == (255, 0, 0, 255) and r.pixel(3, 3)[3] == 255,
        sum(1 for a in r.alpha if a == 255) == 16,
        hr.pixel(0, 0) == (0, 0, 255, 128) and hr.pixel(1, 0)[3] == 255
        and hr.pixel(3, 0)[3] == 0 and hr.pixel(0, 1)[3] == 0,
        rr.pixel(4, 4)[3] == 0 and rr.pixel(1, 1)[3] == 255
        and nr.pixel(4, 4)[3] == 255,
        lr.pixel(5, 4) == (0, 0, 0, 255) and lr.pixel(5, 5) == (0, 0, 0, 255)
        and all(lr.pixel(5, y)[3] == 0 for y in (3, 6)) and lr.pixel(0, 5)[3] == 0,
        orr.pixel(1, 1)[3] in (127, 128),
        out["node"] == NODE and out["covered"] == 9 and out["width"] == 6
        and out["digest"] == rasterize_scene(parse_svg(svg)).digest(),
        run(b"x") == b"x" and _raises(lambda: rasterize_scene({"items": []}))
        and _raises(lambda: _spans([], 0.5, "xor")),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка svg_raster: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
