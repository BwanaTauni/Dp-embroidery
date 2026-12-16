"""Проверка заявки рендеринга, включая выбор фактуры студии."""
from __future__ import annotations
import json
import math
from src.errors import EXIT_OK, ChevronError
import src.nodes.catalog as catalog
import src.studio_params as studio
from src.thread_config import QUALITY_ORDER
NODE = "params"
VERSION = 1
SIDE_MIN, SIDE_MAX = 1, 4096
COLORS_MIN, COLORS_MAX = 1, 16
FITS = ("contain", "cover", "stretch")
LABEL_MAX = 15
REQUIRED = ("version", "input", "width", "height", "colors")
OPTIONAL = ("output", "fit", "background", "fill", "overrides", "stitch",
            "thickness_px", "angle_deg", "density", "preview_bg",
            "render_quality", "preview_quality", "shader_style") + studio.KEYS
DEFAULT_STYLE = {
    "taper_p": 2.2, "taper_q": 0.65, "puncture_k": 0.35, "ambient": 0.52,
    "diffuse": 0.48, "sheen": 0.22, "spec_exp": 6.0, "fiber_amp": 0.06,
    "stitch_amp": 0.07, "gap_thread": 0.34, "gap_bg": 0.30,
    "min_half_px": 0.5,
}
STYLE_RANGES = {
    "taper_p": (1.0, 6.0), "taper_q": (0.1, 3.0), "puncture_k": (0.0, 1.0),
    "ambient": (0.0, 1.5), "diffuse": (0.0, 1.5), "sheen": (0.0, 1.0),
    "spec_exp": (1.0, 32.0), "fiber_amp": (0.0, 0.5),
    "stitch_amp": (0.0, 0.5), "gap_thread": (0.0, 1.0), "gap_bg": (0.0, 1.0),
    "min_half_px": (0.0, 4.0),
}
def _is_int(value):
    """Целое число, но не bool."""
    return type(value) is int
def _check_int(value, name, lo, hi):
    """Целое в границах lo..hi, иначе params.range."""
    if not _is_int(value) or not lo <= value <= hi:
        raise ChevronError("params.range", f"{name}={value!r} вне {lo}..{hi}")
    return value
def _number(value, name, lo, hi):
    """Проверить конечное число в заданном диапазоне."""
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not lo <= value <= hi):
        raise ChevronError("params.range", f"{name}={value!r} вне {lo}..{hi}")
    return float(value)
def parse_hex(text):
    """Строка «#rgb» или «#rrggbb» -> [r, g, b]; битая -> params.invalid."""
    if not isinstance(text, str):
        raise ChevronError("params.invalid", f"цвет не строка: {text!r}")
    t = text.strip().lower()
    if not t.startswith("#"):
        raise ChevronError("params.invalid", f"цвет без #: {text!r}")
    h = t[1:]
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6 or any(ch not in "0123456789abcdef" for ch in h):
        raise ChevronError("params.invalid", f"цвет не читается: {text!r}")
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
def _color_field(value, name):
    """Цвет заявки: hex-строка или [r, g, b] -> [r, g, b]."""
    if isinstance(value, str):
        return parse_hex(value)
    if (isinstance(value, list) and len(value) == 3
            and all(_is_int(c) and 0 <= c <= 255 for c in value)):
        return list(value)
    raise ChevronError("params.invalid", f"{name}: цвет {value!r} не читается")
def _style_value(key, value):
    """Значение стиля: число (не bool) в границах STYLE_RANGES -> float."""
    if key not in DEFAULT_STYLE:
        raise ChevronError("params.style", f"неизвестный параметр стиля {key!r}")
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(float(value))):
        raise ChevronError("params.style", f"{key}={value!r} не число")
    lo, hi = STYLE_RANGES[key]
    if not lo <= float(value) <= hi:
        raise ChevronError("params.range", f"{key}={value!r} вне {lo}..{hi}")
    return float(value)
def blend_style(stitch=None):
    """Слить DEFAULT_STYLE + stitch.style + calibration.overrides -> словарь."""
    if stitch is None:
        stitch = {}
    if not isinstance(stitch, dict):
        raise ChevronError("params.invalid", "stitch должен быть словарём")
    for key in stitch:
        if key not in ("style", "calibration"):
            raise ChevronError("params.unknown", f"поле stitch.{key}")
    style = dict(DEFAULT_STYLE)
    layers = [(stitch.get("style") or {})]
    calib = stitch.get("calibration") or {}
    if not isinstance(calib, dict):
        raise ChevronError("params.invalid", "calibration должен быть словарём")
    for key in calib:
        if key != "overrides":
            raise ChevronError("params.unknown", f"поле calibration.{key}")
    layers.append(calib.get("overrides") or {})
    for layer in layers:
        if not isinstance(layer, dict):
            raise ChevronError("params.invalid", "слой стиля должен быть словарём")
        for key in layer:
            style[key] = _style_value(key, layer[key])
    return style
def _thread_index(value):
    """Нитка из переопределения: номер 0..63, hex каталога или название."""
    if _is_int(value):
        return _check_int(value, "thread", 0, catalog.COUNT - 1)
    if isinstance(value, str):
        t = value.strip().lower().lstrip("#")
        if len(t) == 6 and all(ch in "0123456789abcdef" for ch in t):
            for i in range(catalog.COUNT):
                if catalog.hex_of(i).lower() == t:
                    return i
            raise ChevronError("params.unknown", f"нет нитки {value!r}")
        return catalog.by_name(value)
    raise ChevronError("params.invalid", f"нитка {value!r} не читается")
def normalize_overrides(raw):
    """Переопределения -> ровный список {"label", "rgb", "thread"}."""
    if raw is None:
        return []
    if not isinstance(raw, dict):
        raise ChevronError("params.invalid", "overrides должен быть словарём")
    out = []
    for key, val in raw.items():
        thread = _thread_index(val)
        if isinstance(key, str) and key.strip().startswith("#"):
            out.append({"label": None, "rgb": parse_hex(key), "thread": thread})
            continue
        try:
            label = int(str(key).strip())
        except ValueError as exc:
            raise ChevronError("params.invalid",
                               f"ключ overrides {key!r} не цвет и не метка") from exc
        _check_int(label, "label", 0, LABEL_MAX)
        out.append({"label": label, "rgb": None, "thread": thread})
    out.sort(key=lambda e: (e["label"] is None, e["label"] or 0,
                            e["rgb"] or [0, 0, 0]))
    return out
def _quality(value, name, choices=QUALITY_ORDER):
    """Проверить уровень качества заявки."""
    if name == "shader_style":
        choices = ("macro", "classic")
    if not isinstance(value, str) or value not in choices:
        raise ChevronError("params.range", f"{name}={value!r}")
    return value
def validate_request(obj):
    """Заявка RenderRequest v1 -> нормализованный словарь или отказ."""
    if not isinstance(obj, dict):
        raise ChevronError("params.invalid", "заявка должна быть словарём")
    for key in obj:
        if key not in REQUIRED and key not in OPTIONAL:
            raise ChevronError("params.unknown", f"поле заявки {key!r}")
    for key in REQUIRED:
        if key not in obj:
            raise ChevronError("params.invalid", f"нет поля {key!r}")
    if not _is_int(obj["version"]) or obj["version"] != VERSION:
        raise ChevronError("params.invalid", f"version={obj['version']!r}")
    src = obj["input"]
    if not isinstance(src, str) or not src.strip():
        raise ChevronError("params.invalid", f"input={src!r}")
    out = obj.get("output", "out")
    if not isinstance(out, str) or not out.strip():
        raise ChevronError("params.invalid", f"output={out!r}")
    fit = obj.get("fit", "contain")
    if fit not in FITS:
        raise ChevronError("params.range", f"fit={fit!r}")
    fill = obj.get("fill", "chevron_satin")
    if not isinstance(fill, str) or not fill.strip():
        raise ChevronError("params.invalid", f"fill={fill!r}")
    return {
        "shader_style": _quality(obj.get("shader_style", "macro"), "shader_style"),
        "render_quality": _quality(obj.get("render_quality", "detailed"), "render_quality"),
        "preview_quality": _quality(obj.get("preview_quality", "fast"), "preview_quality"),
        "density": _number(obj.get("density", 1.0), "density", 0.5, 2.0),
        "preview_bg": _quality(obj.get("preview_bg", "white"), "preview_bg", ("white", "grey")),
        "version": VERSION, "input": src, "output": out, "fit": fit, "fill": fill,
        "width": _check_int(obj["width"], "width", SIDE_MIN, SIDE_MAX),
        "height": _check_int(obj["height"], "height", SIDE_MIN, SIDE_MAX),
        "colors": _check_int(obj["colors"], "colors", COLORS_MIN, COLORS_MAX),
        "thickness_px": _number(obj.get("thickness_px", 3.0), "thickness_px", 1.5, 8.0),
        "angle_deg": _number(obj.get("angle_deg", 0.0), "angle_deg", 0.0, 180.0),
        "background": _color_field(obj.get("background", "#ffffff"), "background"),
        "overrides": normalize_overrides(obj.get("overrides")),
        "style": blend_style(obj.get("stitch")), **studio.validate(obj),
    }
def run(data):
    """Приём стенда: конверт {"node": "params", "request": {...}} -> сводка."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    req = validate_request(obj.get("request"))
    summary = {"node": NODE, "ok": True, "width": req["width"],
               "height": req["height"], "colors": req["colors"],
               "fit": req["fit"], "fill": req["fill"],
               "background": req["background"], "style": req["style"],
               "overrides": len(req["overrides"])}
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
    """Самопроверка: границы полей, стиль и порядок слияния, переопределения."""
    base = {"version": 1, "input": "in.png", "width": 8, "height": 8, "colors": 4}
    vr = lambda kw: validate_request(dict(base, **kw))
    req, bs, st = vr({}), blend_style, "stitch"
    edge = vr({"width": 4096, "colors": 16, "fit": "stretch", "background": [1, 2, 3]})
    styled = vr({st: {"style": {"ambient": 0.6, "sheen": 0.1},
                      "calibration": {"overrides": {"ambient": 0.9}}}})
    ov = vr({"overrides": {"#ff0000": 12, "0": "Белый", "1": "#c2189a"}})
    out = json.loads(run(json.dumps({"node": NODE, "request": base})
                         .encode()).decode("utf-8"))
    bad = [(vr, {"width": 0}, "range"), (vr, {"colors": 17}, "range"),
           (vr, {"width": 1.0}, "range"), (vr, {"width": True}, "range"),
           (vr, {"version": 2}, "invalid"), (vr, {"x": 1}, "unknown"),
           (validate_request, {"version": 1}, "invalid"), (vr, {"input": "  "}, "invalid"),
           (vr, {"fit": "crop"}, "range"), (bs, {"style": {"bad": 1}}, "style"),
           (bs, {"style": {"ambient": "a"}}, "style"),
           (bs, {"style": {"ambient": 2.0}}, "range"), (bs, {"cal": {}}, "unknown"),
           (vr, {"overrides": {"#12": 1}}, "invalid"), (vr, {"overrides": {"16": 1}}, "range"),
           (vr, {"overrides": {"0": 64}}, "range"), (vr, {"overrides": {"0": "Нет"}}, "unknown")]
    style = styled["style"]
    checks = [
        req["style"] == {k: float(v) for k, v in DEFAULT_STYLE.items()}
        and req["fit"] == "contain" and req["background"] == [255, 255, 255]
        and req["fill"] == "chevron_satin" and req["overrides"] == [],
        edge["width"] == 4096 and edge["colors"] == 16 and edge["fit"] == "stretch"
        and edge["background"] == [1, 2, 3],
        (style["ambient"], style["sheen"], style["diffuse"]) == (0.9, 0.1, 0.48),
        ov["overrides"] == [{"label": 0, "rgb": None, "thread": 0},
                            {"label": 1, "rgb": None, "thread": 11},
                            {"label": None, "rgb": [255, 0, 0], "thread": 12}],
        parse_hex("#0f0") == [0, 255, 0] and parse_hex(" #ABCDEF ") == [171, 205, 239]
        and all(_raises("params." + k, lambda f=f, kw=kw: f(kw)) for f, kw, k in bad),
        out["node"] == NODE and out["ok"] and out["width"] == 8
        and out["style"]["taper_p"] == 2.2 and out["overrides"] == 0
        and run(b"x") == b"x",
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка params: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20
if __name__ == "__main__":
    raise SystemExit(selftest())
