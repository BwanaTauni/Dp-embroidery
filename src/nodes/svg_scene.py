"""Разбор фигур и стилей SVG-сцены."""
from __future__ import annotations
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from src.errors import EXIT_OK, ChevronError
import src.nodes.svg_xform as xf
import src.nodes.svg_paint as paint
from src.nodes.svg_path import parse_path
NODE = "svg_scene"
SHAPES = ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path")
SKIP = ("defs", "title", "desc", "metadata")
NAMED = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
         "green": (0, 128, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0),
         "cyan": (0, 255, 255), "magenta": (255, 0, 255), "gray": (128, 128, 128)}
INHERIT = ("fill", "stroke", "stroke-width", "opacity", "fill-opacity", "stroke-opacity")
DEFAULTS = {"fill": "black", "stroke": "none", "stroke-width": "1", "opacity": "1",
            "fill-opacity": "1", "stroke-opacity": "1"}
ELLIPSE_STEPS = 32
def _tag(el):
    """Локальное имя тега без пространства имён."""
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
def _num(el, name, default=None):
    """Число из атрибута элемента; нет атрибута — default."""
    raw = el.get(name)
    if raw is None and default is None:
        raise ChevronError("data.corrupt", f"нет атрибута {name}")
    try:
        return default if raw is None else float(str(raw).strip())
    except ValueError as exc:
        raise ChevronError("data.corrupt", f"{name}={raw!r}") from exc

def parse_color(text):
    """Цвет SVG -> (r, g, b) или None («none»/пусто); иначе data.corrupt."""
    if text is None:
        return None
    t = str(text).strip().lower()
    if t in ("", "none", "transparent"):
        return None
    if t in NAMED:
        return NAMED[t]
    if t.startswith("#"):
        h = t[1:]
        h = "".join(ch * 2 for ch in h) if len(h) == 3 else h
        if len(h) == 6 and all(ch in "0123456789abcdef" for ch in h):
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    if t.startswith("rgb(") and t.endswith(")"):
        parts = t[4:-1].replace(",", " ").split()
        if len(parts) == 3 and all(p.isdigit() and int(p) <= 255 for p in parts):
            return tuple(int(p) for p in parts)
    raise ChevronError("data.corrupt", f"цвет не читается: {text!r}")

def _style_of(el, inherited, css=None):
    """Стиль элемента: наследование + style="..." + атрибуты."""
    st = dict(inherited)
    for part in (el.get("style") or "").split(";"):
        key, sep, val = part.partition(":")
        if sep:
            st[key.strip()] = val.strip()
    for key in INHERIT:
        if el.get(key) is not None:
            st[key] = el.get(key)
    if css:
        for name in (el.get("class") or "").split():
            st.update(css.get(name, {}))
        st.update(paint.declarations(el.get("style") or ""))
    return st

def _shape_subs(el, name):
    """Подпути фигуры до преобразований -> [{closed, points}]."""
    if name in ("polyline", "polygon"):
        toks = (el.get("points") or "").replace(",", " ").split()
        if len(toks) % 2 or not toks:
            raise ChevronError("data.corrupt", "точки фигуры не читаются")
        try:
            pts = [(float(toks[i]), float(toks[i + 1]))
                   for i in range(0, len(toks), 2)]
        except ValueError as exc:
            raise ChevronError("data.corrupt", "точки фигуры не числа") from exc
        return [{"closed": name == "polygon", "points": pts}]
    if name == "rect":
        x, y = _num(el, "x", 0.0), _num(el, "y", 0.0)
        w, h = _num(el, "width"), _num(el, "height")
        if w <= 0 or h <= 0:
            raise ChevronError("data.corrupt", "прямоугольник нулевого размера")
        return [{"closed": True, "points": [(x, y), (x + w, y),
                                            (x + w, y + h), (x, y + h)]}]
    if name in ("circle", "ellipse"):
        cx, cy = _num(el, "cx", 0.0), _num(el, "cy", 0.0)
        rx = _num(el, "r") if name == "circle" else _num(el, "rx")
        ry = rx if name == "circle" else _num(el, "ry")
        if rx <= 0 or ry <= 0:
            raise ChevronError("data.corrupt", "эллипс нулевого радиуса")
        pts = [(cx + rx * math.cos(2 * math.pi * k / ELLIPSE_STEPS),
                cy + ry * math.sin(2 * math.pi * k / ELLIPSE_STEPS))
               for k in range(ELLIPSE_STEPS)]
        return [{"closed": True, "points": pts}]
    if name == "line":
        pts = [(_num(el, "x1", 0.0), _num(el, "y1", 0.0)),
               (_num(el, "x2", 0.0), _num(el, "y2", 0.0))]
        return [{"closed": False, "points": pts}]
    return parse_path(el.get("d", ""))

def _item(el, name, st, m):
    """Фигура -> элемент сцены (координаты уже в системе холста)."""
    fill, stroke = parse_color(st["fill"]), parse_color(st["stroke"])
    if fill is None and stroke is None:
        return None
    try:
        nums = [max(0.0, float(st["stroke-width"])),
                min(1.0, max(0.0, float(st["fill-opacity"]))),
                min(1.0, max(0.0, float(st["stroke-opacity"]))),
                min(1.0, max(0.0, float(st["opacity"])))]
    except ValueError as exc:
        raise ChevronError("data.corrupt", f"стиль фигуры: {exc}") from exc
    subs = [{"closed": s["closed"],
             "points": [list(xf.apply(m, x, y)) for x, y in s["points"]]}
            for s in _shape_subs(el, name)]
    return {"name": name, "subpaths": subs,
            "fill": list(fill) if fill else None,
            "stroke": list(stroke) if stroke else None,
            "stroke_width": nums[0], "fill_opacity": nums[1],
            "stroke_opacity": nums[2], "opacity": nums[3]}

def _walk(el, st, m, items, depth=0, paints=None):
    """Обход дерева: группы наследуют стиль и умножают матрицу."""
    if depth > 64:
        raise ChevronError("data.corrupt", "слишком глубокая вложенность")
    for child in el:
        name = _tag(child)
        if name in SKIP:
            continue
        mat = xf.multiply(m, xf.parse_transform(child.get("transform")))
        css, colors = paints if paints else ({}, {})
        cst = _style_of(child, st, css)
        if name in ("svg", "g"):
            _walk(child, cst, mat, items, depth + 1, paints)
        elif name in SHAPES:
            cst = dict(cst, fill=paint.paint(cst["fill"], colors),
                       stroke=paint.paint(cst["stroke"], colors))
            item = _item(child, name, cst, mat)
            items.append(item) if item is not None else None

def _dims(root):
    """Размеры холста -> (ширина, высота, viewBox|None)."""
    vb = root.get("viewBox") or root.get("viewbox")
    box = None
    if vb:
        try:
            box = [float(x) for x in vb.replace(",", " ").split()]
        except ValueError as exc:
            raise ChevronError("data.corrupt", f"viewBox: {vb!r}") from exc
        if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
            raise ChevronError("data.corrupt", f"viewBox: {vb!r}")
    w = _num(root, "width", None if box is None else box[2])
    h = _num(root, "height", None if box is None else box[3])
    if w <= 0 or h <= 0:
        raise ChevronError("data.corrupt", f"размер SVG {w}x{h}")
    return w, h, box

def parse_svg(text):
    """Текст SVG -> сцена {"width", "height", "viewbox", "items"}."""
    if not isinstance(text, str) or not text.strip():
        raise ChevronError("data.corrupt", "SVG пуст")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ChevronError("data.corrupt", f"XML не разбирается: {exc}") from exc
    if _tag(root) != "svg":
        raise ChevronError("data.corrupt", f"корень не <svg>, а <{_tag(root)}>")
    width, height, box = _dims(root)
    base = xf.IDENTITY
    if box is not None:
        sx, sy = width / box[2], height / box[3]
        base = (sx, 0.0, 0.0, sy, -box[0] * sx, -box[1] * sy)
    items = []
    paints = (paint.classes(root), paint.gradients(root, parse_color))
    _walk(root, _style_of(root, DEFAULTS, paints[0]), base, items, paints=paints)
    return {"width": width, "height": height, "viewbox": box, "items": items}

def scene_digest(scene):
    """Отпечаток сцены: sha256 ровного JSON с округлением до 6 знаков."""
    def rnd(v):
        if isinstance(v, float):
            return round(v, 6) + 0.0
        if isinstance(v, list):
            return [rnd(x) for x in v]
        return {k: rnd(x) for k, x in v.items()} if isinstance(v, dict) else v
    text = json.dumps(rnd(scene), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def run(data):
    """Приём стенда: конверт -> сводка JSON; чужие данные насквозь."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    scene = parse_svg(obj.get("svg"))
    summary = {"node": NODE, "width": round(scene["width"], 6),
               "height": round(scene["height"], 6), "items": len(scene["items"]),
               "digest": scene_digest(scene)}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")
def _raises(fn):
    """Вызов обязан дать ChevronError (вид data.corrupt не проверяется)."""
    try:
        fn()
    except ChevronError:
        return True
    return False

def selftest():
    """Самопроверка: фигуры, стили, преобразования, viewBox, отказы."""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'
           '<g transform="translate(10,0)" fill="#ff0000" style="stroke:blue">'
           '<rect x="0" y="0" width="20" height="10"/>'
           '<circle cx="10" cy="10" r="5" fill="none"/></g>'
           '<path d="M0 0 L5 5 Z" stroke="black" stroke-width="2"/></svg>')
    sc = parse_svg(svg)
    it = sc["items"]
    vb = parse_svg('<svg viewBox="0 0 10 10" width="20" height="20">'
                   '<rect width="10" height="10" fill="white"/></svg>')
    bad = ('<svg><rect/></svg>', '<svg', '<html/>', '',
           '<svg><g transform="zoom(2)"><rect width="1" height="1"/></g></svg>')
    p0, p2 = it[0]["subpaths"][0]["points"][0], it[0]["subpaths"][0]["points"][2]
    checks = [
        len(it) == 3 and sc["width"] == 100.0 and sc["height"] == 50.0,
        it[0]["fill"] == [255, 0, 0] and it[0]["stroke"] == [0, 0, 255]
        and p0 == [10.0, 0.0] and p2 == [30.0, 10.0],
        it[1]["fill"] is None and it[1]["stroke"] == [0, 0, 255]
        and len(it[1]["subpaths"][0]["points"]) == ELLIPSE_STEPS,
        it[2]["fill"] == [0, 0, 0] and it[2]["stroke_width"] == 2.0
        and it[2]["subpaths"][0]["closed"]
        and it[2]["subpaths"][0]["points"][1] == [5.0, 5.0],
        vb["viewbox"] == [0.0, 0.0, 10.0, 10.0]
        and vb["items"][0]["subpaths"][0]["points"][2] == [20.0, 20.0],
        parse_color("#0f0") == (0, 255, 0) and parse_color("rgb(1,2,3)") == (1, 2, 3),
        _raises(lambda: parse_color("olive")),
        scene_digest(sc) == scene_digest(parse_svg(svg)) and run(b"x") == b"x",
        all(_raises(lambda x=x: parse_svg(x)) for x in bad),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка svg_scene: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20
if __name__ == "__main__":
    raise SystemExit(selftest())
