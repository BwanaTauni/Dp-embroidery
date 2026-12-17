"""Сборка кадра из образцов стежков и цветов нитей."""
from __future__ import annotations
import base64, hashlib
from array import array
import json
from src.errors import EXIT_OK, ChevronError
import src.nodes.fabric as fabric
import src.nodes.fill_chevron as fc
import src.nodes.fills as fills
from src.nodes.fills import Sample
from src.nodes.stitch import Shader
from src.raster import Raster
from src.thread_config import (SHADOW_OFFSETS, QUALITY_PRESETS, contour, choose_shader,
                               contact_shadow, SHORT45_PUNCTURE)
from src.nodes.stitch_macro import configure_short, height_contact
from src.nodes.fill_tatami import shade_layers as layers, flood_background
from src.nodes.fill_interlock import interlock, backing
from src.nodes.underlay import underlay, overlay
from src.nodes.layer_shadow import draw_seam
NODE = "render_fill"
LABEL_BG = 255
GAP_BG = 0.30
def _check_rgb(color):
    ok = (isinstance(color, (tuple, list)) and len(color) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in color))
    if not ok:
        raise ChevronError("params.invalid", f"цвет {color!r}")
    return (color[0], color[1], color[2])
def _check_labels(labels, width, height):
    if len(labels) != width * height:
        raise ChevronError("data.corrupt",
                           f"метки {len(labels)} != {width * height}")
    return labels
def _split_style(style):
    if style is None:
        return None, GAP_BG
    if not isinstance(style, dict):
        raise ChevronError("params.style", "стиль должен быть словарём")
    gap = style.get("gap_bg", GAP_BG)
    if (isinstance(gap, bool) or not isinstance(gap, (int, float))
            or not 0.0 <= float(gap) <= 1.0):
        raise ChevronError("params.range", f"gap_bg={gap!r}")
    rest = {k: v for k, v in style.items() if k not in ("gap_bg", "gap_thread")}
    return rest, float(gap)
def _thread_at(label, threads, cache):
    if label not in cache:
        if not 0 <= label < len(threads):
            raise ChevronError("data.corrupt", f"метка {label} вне палитры")
        cache[label] = _check_rgb(threads[label])
    return cache[label]
def _shadow(out, active, quality=None):
    w, h = out.width, out.height; shadow = {}
    for i in active:
        y, x = divmod(i, w)
        for dx, dy, strength in SHADOW_OFFSETS:
            if x + dx < w and y + dy < h:
                j = (y + dy) * w + x + dx
                boost = 1 + 3 * QUALITY_PRESETS.get(quality, {}).get('occlusion', 0)
                value = min(255, int((strength * out.alpha[i] + 127) / 255 * boost))
                shadow[j] = max(shadow.get(j, 0), value)
    for i, strength in shadow.items():
        alpha = out.alpha[i]
        behind = (strength * (255 - alpha) + 127) // 255
        total = alpha + behind
        if behind and total:
            j = i * 3
            for k in range(3):
                out.rgb[j + k] = (out.rgb[j + k] * alpha + total // 2) // total
            out.alpha[i] = total
def _transparent(labels, threads, layout, style, thickness, samples, material, quality,
                 shader_style):
    w, h = layout['width'], layout['height']
    labels = flood_background(labels, w, h)
    if samples is not None and layout.get("texture_preset"):
        labels, samples = interlock(labels, threads, samples, layout)
    sh_style, _ = _split_style(style)
    sh = choose_shader(sh_style, thickness, material, quality, shader_style, Shader, True)
    configure_short(sh, layout, SHORT45_PUNCTURE)
    if hasattr(sh, 'kernel'): sh.kernel.angle = layout.get('angle_deg', 0) * .017453292519943295
    height_buf = array('f', [-1.0]) * len(labels) if layout.get('texture_preset') else None
    out = Raster.blank(w, h)
    cache = {}; active = []
    if height_buf is not None and samples is not None and hasattr(sh, "kernel"):
        active = underlay(out, labels, threads, samples, layout, height_buf)
    indices = range(len(labels)) if samples is None else samples.keys()
    for i in indices:
        if not 0 <= i < len(labels): continue
        label = labels[i]
        if label == LABEL_BG: continue
        y, x = divmod(i, w)
        sample = fc.sample_at(x + 0.5, y + 0.5, layout) if samples is None else samples.get(i)
        arg = tuple(sample) if sample and isinstance(sh, Shader) else sample
        thread = _thread_at(label, threads, cache)
        previous = height_buf[i] if height_buf is not None else -1
        if height_buf is not None: height_buf[i] = -1
        if draw_seam(out, i, arg, sh, thread, threads, height_buf):
            if out.alpha[i]: active.append(i)
        elif height_buf is not None: height_buf[i] = previous
    if samples is not None and layout.get("texture_preset") and hasattr(sh, "kernel"):
        active.extend(backing(out, labels, threads, samples, sh))
    if height_buf is None: _shadow(out, active, quality)
    else: out.height_map = array('f', (max(0.0, v) for v in height_buf))
    if samples is not None and layout.get('fill_mode') != 'short_45':
        contour(out, labels, threads, sh, _thread_at)
    if height_buf is None and quality in ('detailed', 'enhanced') and shader_style == 'macro':
        contact_shadow(out, labels)
    return out
def _opaque(sh, thread, sample, back, quality, height_buf=None, index=None):
    if sample is None:
        return back
    if quality is None:
        return sh.shade(thread, tuple(sample)) or back
    arg = tuple(sample) if isinstance(sh, Shader) else sample
    px, alpha = layers(sh, thread, arg, height_buf, index)
    if px is None:
        return back
    return tuple((px[k] * alpha + back[k] * (255 - alpha) + 127) // 255 for k in range(3))
def render(labels, threads, layout, style=None, thickness=None,
           bg=(255, 255, 255), fabric_base=None, skip_bg=False, samples=None, material=None,
           quality=None, shader_style='macro'):
    bg = _check_rgb(bg); w, h = layout["width"], layout["height"]
    _check_labels(labels, w, h)
    thick = layout["thickness"] if thickness is None else thickness
    if skip_bg:
        return _transparent(labels, threads, layout, style, thick, samples, material, quality,
                            shader_style)
    sh_style, gap_bg = _split_style(style)
    sh = choose_shader(sh_style, thick, material, quality, shader_style, Shader, False)
    configure_short(sh, layout, SHORT45_PUNCTURE)
    if hasattr(sh, 'kernel'): sh.kernel.angle = layout.get('angle_deg', 0) * .017453292519943295
    height_buf = array('f', [-1.0]) * len(labels) if layout.get('texture_preset') else None
    gap_scale = 1.0 - gap_bg; gap = tuple(int(c * gap_scale + 0.5) for c in bg)
    out = fabric.make(w, h, fabric_base) if fabric_base is not None else Raster.solid(w, h, bg)
    buf = out.rgb
    cache = {}
    for y in range(h):
        row = y * w
        for x in range(w):
            lab = labels[row + x]
            if lab == LABEL_BG:
                if fabric_base is not None:
                    j = (row + x) * 3
                    buf[j:j + 3] = bytes(fabric.shadow(buf[j:j + 3], labels, w, h, x, y))
                continue
            thread = _thread_at(lab, threads, cache)
            s = (fc.sample_at(float(x) + 0.5, float(y) + 0.5, layout)
                 if samples is None else samples.get(row + x))
            j = (row + x) * 3
            back = gap if fabric_base is None else tuple(int(v * gap_scale + 0.5)
                                                         for v in buf[j:j + 3])
            px = _opaque(sh, thread, s, back, quality, height_buf, row + x)
            buf[j], buf[j + 1], buf[j + 2] = px
    if height_buf is not None: out.height_map = array('f', (max(0.0, v) for v in height_buf))
    if height_buf is None and quality in ('detailed', 'enhanced') and shader_style == 'macro':
        contact_shadow(out, labels)
    return out
def render_stats(labels, threads, layout, style=None, thickness=None):
    w, h = layout["width"], layout["height"]
    _check_labels(labels, w, h)
    sh_style, _gap = _split_style(style)
    sh = Shader(sh_style, layout["thickness"] if thickness is None else thickness)
    covered = gaps = bg_n = 0; cache = {}
    for y in range(h):
        row = y * w
        for x in range(w):
            lab = labels[row + x]
            if lab == LABEL_BG:
                bg_n += 1
                continue
            s = fc.sample_at(float(x) + 0.5, float(y) + 0.5, layout)
            if sh.shade(_thread_at(lab, threads, cache), tuple(s)) is None:
                gaps += 1
            else:
                covered += 1
    return {"pixels": w * h, "covered": covered, "gaps": gaps, "bg": bg_n}
def run(data):
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    w, h = int(obj.get("width", 8)), int(obj.get("height", 8))
    try:
        labels = base64.b64decode(str(obj.get("labels", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "labels: base64 не читается") from exc
    layout = fc.describe(w, h, obj.get("thickness", fc.DEFAULT_THICKNESS),
                         obj.get("period", fc.DEFAULT_PERIOD))
    threads = obj.get("threads") or []
    rast = render(labels, threads, layout, obj.get("style"),
                  bg=_check_rgb(obj.get("background", [255, 255, 255])))
    stats = render_stats(labels, threads, layout, obj.get("style"),
                         obj.get("thickness", layout["thickness"]))
    summary = {"node": NODE, "width": w, "height": h,
               "digest": hashlib.sha256(bytes(rast.rgb)).hexdigest()}
    summary.update(stats)
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")
def _raises(kind, fn):
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False
def selftest():
    lay = fc.describe(8, 8, thickness=4.0, amplitude=0.0)
    labels, bg_only = bytes([0] * 64), bytes([LABEL_BG] * 64)
    threads, back = [(200, 30, 30), (10, 200, 10)], (10, 20, 30)
    r = render(bg_only, threads, lay, bg=back)
    r2 = render(labels, threads, lay, bg=back)
    gap_r = render(labels, threads, lay, bg=back, style={"gap_bg": 1.0})
    env = json.dumps({"node": NODE, "width": 2, "height": 1,
                      "labels": base64.b64encode(bytes([0, LABEL_BG])).decode(),
                      "threads": [[200, 30, 30]], "thickness": 1.0,
                      "period": 4.0}).encode("utf-8")
    out = json.loads(run(env).decode("utf-8")); stat = render_stats(labels, threads, lay)
    man = render(bytes([0, LABEL_BG]), threads, fc.describe(2, 1, 1.0, 4.0))
    checks = [
        r.pixel(0, 0) == (10, 20, 30, 255) and r.pixel(7, 7) == (10, 20, 30, 255),
        r2.pixel(0, 0) == (7, 14, 21, 255) and gap_r.pixel(0, 0) == (0, 0, 0, 255),
        r2.pixel(0, 3)[0] > r2.pixel(0, 3)[1] * 2 and r2.pixel(0, 3)[0] < 200,
        render(labels, threads, lay, bg=back).digest() == r2.digest(),
        stat["pixels"] == 64 and stat["bg"] == 0 and stat["gaps"] > 0
        and stat["covered"] + stat["gaps"] == 64,
        render_stats(bg_only, threads, lay) == {"pixels": 64, "covered": 0,
                                                "gaps": 0, "bg": 64},
        out["node"] == NODE and out["width"] == 2 and out["bg"] == 1
        and out["pixels"] == 2 and out["gaps"] == 0 and out["covered"] == 1
        and out["height"] == 1,
        out["digest"] == hashlib.sha256(bytes(man.rgb)).hexdigest(),
        _raises("data.corrupt", lambda: render(bytes([0] * 5), threads, lay))
        and _raises("data.corrupt", lambda: render(bytes([3] * 64), threads, lay))
        and _raises("params.invalid", lambda: render(labels, [(300, 0, 0)], lay))
        and _raises("params.invalid", lambda: render(labels, threads, lay, bg=(0, 0)))
        and _raises("params.range", lambda: render(labels, threads, lay,
                                                   style={"gap_bg": 2.0}))
        and run(b"x") == b"x",
        fills.get("chevron_satin") is fc.ChevronSatinFill
        and isinstance(fc.sample_at(0.5, 0.5, lay), Sample),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка render_fill: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20
if __name__ == "__main__":
    raise SystemExit(selftest())
