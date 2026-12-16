"""Сокращение цветов растрового изображения до 1..16 кластеров (median cut).

Пиксели с альфой ниже порога ALPHA_CUT (по умолчанию 128) считаются фоном
и получают метку 255; в подбор цветов они не входят и в кластерах не
учитываются. Остальные пиксели собираются в гистограмму цветов, и метод
медианного сечения (median_cut) делит их на не больше чем colors кластеров.
Если различных цветов меньше, чем colors, кластеров ровно столько, сколько
цветов: лишние пустые кластеры не создаются.

Каждому пикселю назначается метка кластера 0..k-1 (ближайший по redmean из
color_metric) или 255 — прозрачный фон. Результат детерминирован: одинаковый
вход даёт одинаковые метки и палитру.

Функции: quantize(raster, colors, alpha_cut=128) -> {"labels", "palette",
"width", "height"}; palette_raster(labels, palette, width, height, bg) ->
Raster RGB без альфы. Отказы: colors вне 1..16 или не целое — params.range.

Приём стенда: run(data) — конверт {"node": "quantize", "b64": "...",
"colors": N} -> сводка JSON; чужие данные насквозь.
"""
from __future__ import annotations

import base64
import hashlib
import json

from src.errors import EXIT_OK, ChevronError
import src.nodes.color_metric as cm
import src.nodes.load_image as li
import src.nodes.median_cut as mc
from src.raster import Raster

NODE = "quantize"
COLORS_MIN = 1
COLORS_MAX = 16
ALPHA_CUT = 128
LABEL_BG = 255


def _check_colors(colors):
    """Число цветов: целое (не bool) 1..16, иначе params.range."""
    if type(colors) is not int or not COLORS_MIN <= colors <= COLORS_MAX:
        raise ChevronError("params.range", f"число цветов {colors!r}")
    return colors


def _palette_pixels(raster, alpha_cut):
    """Непрозрачные пиксели растра -> список (r, g, b) для гистограммы."""
    rgb, alpha, n = raster.rgb, raster.alpha, raster.width * raster.height
    if alpha is None:
        return bytes(rgb)
    out = bytearray()
    for i in range(n):
        if alpha[i] >= alpha_cut:
            j = i * 3
            out.extend(rgb[j:j + 3])
    return bytes(out)


def _nearest_all(colors, palette):
    """Для каждого уникального цвета гистограммы — номер ближайшего кластера."""
    mapped = {}
    for col in colors:
        best, bi = None, 0
        for i, cl in enumerate(palette):
            d = cm.dist2(col, cl["rgb"])
            if best is None or d < best:
                best, bi = d, i
        mapped[col] = bi
    return mapped


def quantize(raster, colors, alpha_cut=ALPHA_CUT):
    """Растр -> метки кластеров (255 = фон) и палитра кластеров."""
    _check_colors(colors)
    pix = _palette_pixels(raster, alpha_cut)
    hist = mc.histogram(pix)
    palette = mc.split(hist, colors)
    mapped = _nearest_all(sorted(hist), palette)
    n = raster.width * raster.height
    labels = bytearray([LABEL_BG]) * n
    if raster.alpha is None:
        for i in range(n):
            labels[i] = mapped[(raster.rgb[3 * i], raster.rgb[3 * i + 1],
                                raster.rgb[3 * i + 2])]
    else:
        for i in range(n):
            if raster.alpha[i] >= alpha_cut:
                j = i * 3
                labels[i] = mapped[(raster.rgb[j], raster.rgb[j + 1],
                                    raster.rgb[j + 2])]
    return {"labels": labels, "palette": palette, "width": raster.width,
            "height": raster.height}


def labels_digest(labels):
    """Отпечаток меток: sha256 от байтов меток."""
    return hashlib.sha256(bytes(labels)).hexdigest()


def palette_raster(labels, palette, width, height, bg=(255, 255, 255)):
    """Собрать плоскую картинку по меткам: кластер -> его цвет, 255 -> фон."""
    rast = Raster.solid(width, height, bg)
    buf = rast.rgb
    for i, lab in enumerate(labels):
        if lab == LABEL_BG:
            continue
        if lab >= len(palette):
            raise ChevronError("data.corrupt", f"метка {lab} вне палитры")
        r, g, b = palette[lab]["rgb"]
        j = i * 3
        buf[j], buf[j + 1], buf[j + 2] = r, g, b
    return rast


def run(data):
    """Приём стенда: конверт {"node": "quantize", "b64": ..., "colors": N}."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    try:
        raw = base64.b64decode(str(obj.get("b64", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "конверт: base64 не читается") from exc
    fmt, raster = li.load_image(raw, allow_svg=False)
    res = quantize(raster, _check_colors(obj.get("colors")))
    bg_count = sum(1 for lab in res["labels"] if lab == LABEL_BG)
    summary = {"node": NODE, "format": fmt, "width": raster.width,
               "height": raster.height, "k": len(res["palette"]),
               "bg": bg_count, "labels_digest": labels_digest(res["labels"]),
               "palette": [{"rgb": list(c["rgb"]), "count": c["count"]}
                           for c in res["palette"]]}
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
    """Самопроверка: 1 цвет, 2 цвета, фон, край 16, порядок, отказы."""
    r2 = Raster(2, 1, bytes([255, 0, 0, 0, 0, 255]))
    ra = Raster(2, 1, bytes([10, 10, 10, 99, 99, 99]), bytes([255, 0]))
    r16 = Raster(16, 1, bytes([16 * i for i in range(16) for _ in range(3)]))
    q1, q2, q3 = quantize(r2, 1), quantize(r2, 2), quantize(r2, 3)
    qa, q16 = quantize(ra, 4), quantize(r16, 16)
    ppm = b"P6\n2 1\n255\n" + bytes([255, 0, 0, 0, 0, 255])
    env = json.dumps({"node": NODE, "b64": base64.b64encode(ppm).decode(),
                      "colors": 2}).encode("utf-8")
    out = json.loads(run(env).decode("utf-8"))
    flat = palette_raster(q2["labels"], q2["palette"], 2, 1)
    checks = [
        len(q1["palette"]) == 1 and list(q1["labels"]) == [0, 0]
        and q1["palette"][0]["rgb"] == (128, 0, 128),
        len(q2["palette"]) == 2 and q2["palette"][0]["rgb"] == (0, 0, 255)
        and q2["palette"][1]["rgb"] == (255, 0, 0)
        and list(q2["labels"]) == [1, 0],
        qa["palette"] == [{"rgb": (10, 10, 10), "count": 1}]
        and list(qa["labels"]) == [0, LABEL_BG],
        len(q16["palette"]) == 16 and sum(c["count"] for c in q16["palette"]) == 16
        and [c["rgb"] for c in q16["palette"]]
        == [(16 * i, 16 * i, 16 * i) for i in range(16)],
        quantize(r2, 2)["labels"] == q2["labels"]
        and quantize(r2, 2)["palette"] == q2["palette"],
        q3["labels"] == q2["labels"] and len(q3["palette"]) == 2,
        flat.pixel(0, 0) == (255, 0, 0, 255) and flat.pixel(1, 0) == (0, 0, 255, 255),
        palette_raster(qa["labels"], qa["palette"], 2, 1, (1, 2, 3))
        .pixel(1, 0) == (1, 2, 3, 255),
        out["node"] == NODE and out["k"] == 2 and out["bg"] == 0
        and out["width"] == 2 and out["palette"][0]["rgb"] == [0, 0, 255],
        _raises("params.range", lambda: quantize(r2, 0)),
        _raises("params.range", lambda: quantize(r2, 17)),
        _raises("params.range", lambda: quantize(r2, True)),
        _raises("data.corrupt", lambda: palette_raster([9], q2["palette"], 1, 1)),
        run(b"x") == b"x",
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка quantize: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
