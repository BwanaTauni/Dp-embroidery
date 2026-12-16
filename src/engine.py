"""Движок Chevron Stitch Renderer: вся цепочка render_request и три файла.
Шаги: проверить заявку (params) -> прочитать вход -> при необходимости
растеризовать SVG -> привести к размеру заявки (resample.fit) -> наложить
на фон -> before.png -> сократить цвета (quantize) -> подобрать нитки
(map_threads) -> уложить шевронную гладь (fill_chevron) -> собрать кадр
(render_fill) -> after.png -> result.json.
render_request(request, base=None) -> словарь результата. base — папка, от
которой считаются пути input и output (по умолчанию текущая). Файлы:
<output>/before.png, <output>/after.png, <output>/result.json; result.json
ровный: ключи по алфавиту, float до 6 знаков, UTF-8, LF.
Приём стенда: run(data) — конверт {"node": "engine", "request": {...}} ->
сводка JSON без записи файлов; чужие данные насквозь.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from src.errors import EXIT_OK, ChevronError
import src.nodes.catalog as catalog
import src.nodes.color_metric as metric
import src.nodes.fill_tatami as tatami
import src.nodes.encode_png as ep
import src.nodes.fill_chevron as fc
import src.nodes.load_image as li
import src.nodes.map_threads as mt
import src.nodes.quantize as qz
import src.nodes.render_fill as rf
import src.nodes.svg_raster as sr
import src.nodes.svg_scene as ss
import src.params as params
import src.studio_params as studio
import src.textio as tio
from src.raster import Raster
import src.resample as rs
NODE = "engine"
DEFAULT_THICKNESS = 3.0
def load_input(data):
    """Байты входа -> ("svg", текст) или ("raster", Raster)."""
    fmt, payload = li.load_image(data, allow_svg=True)
    if fmt == "svg":
        return fmt, payload
    if not isinstance(payload, Raster):
        raise ChevronError("data.corrupt", "вход не растр")
    return fmt, payload
def _hex(rgb):
    """[r, g, b] -> «rrggbb» строчными буквами."""
    return "%02x%02x%02x" % (rgb[0], rgb[1], rgb[2])
def _input_raster(raw):
    """Формат, растр и сцена SVG без повторного разбора."""
    fmt, payload = load_input(raw)
    if fmt == "svg":
        scene = ss.parse_svg(payload)
        return fmt, sr.rasterize_scene(scene), scene
    return fmt, payload, None
def _background_color(scene):
    """Непрозрачный первый прямоугольник, покрывающий весь холст, либо None."""
    if not scene or not scene.get("items"):
        return None
    item = scene["items"][0]
    if (item.get("name") != "rect" or item.get("fill") is None
            or item.get("opacity", 1) != 1 or item.get("fill_opacity", 1) != 1):
        return None
    paths = item.get("subpaths") or []
    if len(paths) != 1 or not paths[0].get("closed"):
        return None
    pts = paths[0].get("points") or []
    if len(pts) != 4:
        return None
    xs, ys = sorted({p[0] for p in pts}), sorted({p[1] for p in pts})
    if len(xs) != 2 or len(ys) != 2 or len({tuple(p) for p in pts}) != 4:
        return None
    if xs[0] > 0 or ys[0] > 0 or xs[1] < scene["width"] or ys[1] < scene["height"]:
        return None
    return item["fill"]
def _visible_labels(req, pal, scene):
    """Удалить только подтверждённый фон SVG; прозрачные метки уже равны 255."""
    labels = bytearray(pal["labels"])
    color = _background_color(scene) if req["skip_bg"] else None
    if color is None or not pal["palette"]:
        return labels
    idx = min(range(len(pal["palette"])),
              key=lambda i: metric.dist2(color, pal["palette"][i]["rgb"]))
    w, h = req["width"], req["height"]
    border = list(range(w)) + list(range((h - 1) * w, h * w))
    border.extend(i for y in range(1, h - 1) for i in (y * w, y * w + w - 1))
    visible = [labels[i] for i in border if labels[i] != 255]
    if visible and visible.count(idx) * 2 <= len(visible):
        return labels
    todo = [i for i in border if labels[i] == idx]
    while todo:
        i = todo.pop()
        if labels[i] != idx:
            continue
        labels[i] = 255
        y, x = divmod(i, w)
        todo.extend(yy * w + xx for xx, yy in ((x-1,y), (x+1,y), (x,y-1), (x,y+1))
                    if 0 <= xx < w and 0 <= yy < h and labels[yy * w + xx] == idx)
    return labels
def _studio_render(req, pal, threads, layout, scene, bg, modern=False, quality=None):
    """Ткань, образцы заливки и материал; старый путь вызывается отдельно."""
    labels = _visible_labels(req, pal, scene)
    mode = req["fill_mode"]
    samples = None if mode == "chevron" else tatami.prepare(
        labels, req["width"], req["height"], layout, req["max_stitch_len_px"], mode,
        density_px=req["thickness_px"] * req["density"] if modern else None)
    result = rf.render(labels, threads, layout, req["style"], bg=bg,
                       fabric_base=req["fabric_base"], samples=samples,
                       material=req["thread_material"], skip_bg=modern and req["skip_bg"],
                       quality=quality, shader_style=req["shader_style"])
    return result, labels
def _summary(req, request, fmt, pal, rows, labels, studio_active):
    """Сведения о картинке и реально использованных нитях."""
    used = set(labels) - {255}
    active = [row for row in rows if not studio_active or row["index"] in used]
    indices = {row["index"] for row in active}
    palette = [{"index": row["index"], "rgb": list(cl["rgb"]),
                "count": cl["count"], "thread": row["thread"],
                "hex": row["hex"], "name": row["name"], "source": row["source"]}
               for row, cl in zip(rows, pal["palette"]) if row["index"] in indices]
    result = {"version": req["version"], "format": fmt, "width": req["width"],
              "height": req["height"], "fit": req["fit"], "fill": req["fill"],
              "background": _hex(req["background"]), "colors": req["colors"],
              "output": req["output"], "palette": palette,
              "threads": mt.threads_summary(active)["threads"],
              "labels_digest": qz.labels_digest(labels), "style": req["style"]}
    for key in ("thickness_px", "angle_deg", "density", "preview_bg", "render_quality",
                "preview_quality", "shader_style", *studio.KEYS):
        if key in request:
            result[key] = req[key]
    if req["fill_mode"] in ("short_45", "tatami") and "angle_deg" not in request:
        result["angle_deg"] = req["angle_deg"]
    return result
def pipeline(request, base=None):
    """Цепочка без записи файлов -> (before, after, result)."""
    req = params.validate_request(request)
    base = Path(".") if base is None else Path(base)
    src_path = Path(req["input"])
    raw = tio.load_bytes(src_path if src_path.is_absolute() else base / src_path)
    fmt, rast, scene = _input_raster(raw)
    fitted = rs.fit(rast, req["width"], req["height"], req["fit"])
    bg = tuple(req["background"])
    before = fitted.flatten(bg)
    pal = qz.quantize(fitted, req["colors"])
    rows = mt.map_clusters(pal["palette"], req["overrides"])
    threads = [catalog.rgb_of(row["thread"]) for row in rows]
    if req["fill_mode"] in ("short_45", "tatami") and "angle_deg" not in request:
        req["angle_deg"] = 45.0
    layout = fc.describe(req["width"], req["height"], req["thickness_px"],
                         fc.DEFAULT_PERIOD, None, req["style"]["gap_thread"], req["angle_deg"])
    if req["fill_mode"] == "short_45":
        layout["fill_mode"] = "short_45"
    modern = ("fill_mode" in request and "max_stitch_len_px" not in request) or any(
        key in request for key in
        ("density", "preview_bg", "render_quality", "preview_quality", "shader_style",
         "texture_preset"))
    if modern:
        layout["texture_preset"] = req.get("texture_preset", "silky")
        layout["fill_mode"] = req["fill_mode"]
    studio_active = modern or any(key in request for key in studio.KEYS)
    if studio_active:
        quality = req["render_quality"] if modern else None
        after, labels = _studio_render(req, pal, threads, layout, scene, bg, modern, quality)
    else:
        labels = pal["labels"]
        after = rf.render(labels, threads, layout, req["style"], bg=bg)
    result = _summary(req, request, fmt, pal, rows, labels, studio_active)
    return before, after, result
def _digest(rast):
    """Сводка файла: ширина, высота, sha256 байтов PNG."""
    png = ep.encode_png(rast, preserve_alpha=rast.alpha is not None)
    return png, {"width": rast.width, "height": rast.height,
                 "sha256": hashlib.sha256(png).hexdigest()}
def render_request(request, base=None):
    """Полная заявка -> записать три файла и вернуть словарь result.json."""
    before, after, result = pipeline(request, base)
    base = Path(".") if base is None else Path(base)
    out_dir = Path(result["output"])
    out_dir = out_dir if out_dir.is_absolute() else base / out_dir
    before_png, result["before"] = _digest(before)
    after_png, result["after"] = _digest(after)
    result["before"]["file"] = "before.png"
    result["after"]["file"] = "after.png"
    tio.save_bytes(out_dir / "before.png", before_png)
    tio.save_bytes(out_dir / "after.png", after_png)
    tio.save_json(out_dir / "result.json", result)
    return result
def run(data):
    """Приём стенда: конверт {"node": "engine", "request": {...}} -> сводка."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    before, after, result = pipeline(obj.get("request"))
    summary = {"node": NODE, "width": after.width, "height": after.height,
               "fill": result["fill"], "colors": result["colors"],
               "threads": len(result["threads"]),
               "before": before.digest(), "after": after.digest()}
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
    """Самопроверка: полная заявка, три файла, отказы, детерминизм."""
    import tempfile
    ppm = b"P6\n2 2\n255\n" + bytes([255, 0, 0, 0, 0, 255,
                                       255, 0, 0, 0, 0, 255])
    req = {"version": 1, "input": "in.ppm", "output": "out",
           "width": 8, "height": 8, "colors": 2, "fit": "stretch",
           "stitch": {"style": {"ambient": 0.6}}}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "in.ppm").write_bytes(ppm)
        res = render_request(req, tmp)
        files = sorted(p.name for p in (tmp / "out").iterdir())
        res2 = render_request(req, tmp)
        svg = ('<svg width="8" height="8"><rect width="8" height="8" '
               'fill="#00ff00"/></svg>')
        (tmp / "in.svg").write_text(svg, encoding="utf-8")
        res_svg = render_request(dict(req, input="in.svg", colors=1,
                                      output="out_svg"), tmp)
        bad = [("input.missing", lambda: render_request(
                    dict(req, input="нет.ppm"), tmp)),
               ("params.range", lambda: render_request(dict(req, colors=17), tmp)),
               ("input.format", lambda: render_request(
                    dict(req, input="out/result.json"), tmp))]
        checks = [
            files == ["after.png", "before.png", "result.json"],
            res["width"] == 8 and res["height"] == 8 and res["colors"] == 2
            and len(res["palette"]) == 2 and len(res["threads"]) <= 2,
            res["style"]["ambient"] == 0.6 and res["fill"] == "chevron_satin",
            res["after"]["sha256"] == res2["after"]["sha256"]
            and res["before"]["sha256"] == res2["before"]["sha256"] != res["after"]["sha256"],
            tio.load_json(tmp / "out" / "result.json") == res,
            res_svg["format"] == "svg" and res_svg["colors"] == 1
            and res_svg["palette"][0]["rgb"] == [0, 255, 0],
            all(_raises(k, fn) for k, fn in bad),
            _hex([255, 0, 16]) == "ff0010" and run(b"x") == b"x",
        ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка engine: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20
if __name__ == "__main__":
    raise SystemExit(selftest())
