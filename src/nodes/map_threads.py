"""Подбор ниток каталога к кластерам квантования и ручные переопределения.

Палитра кластеров [{"rgb": (r, g, b), "count": n}] и переопределения
({"label": i | None, "rgb": [r,g,b] | None, "thread": 0..63}). Правило:
метка сильнее цвета; цвет сильнее подбора по таблице; иначе — ближайшая
нитка каталога (таблица color_metric 15 бит). Результат: строки {"index",
"cluster_rgb", "thread", "hex", "name", "source"} (source: label/color/
nearest) и threads_summary -> {"threads", "count"}. Отказы: палитра не
список, переопределение не словарь, нитка вне 0..63 — params.range;
неизвестное поле переопределения — params.unknown. run(data) — конверт
{"node": "map_threads", ...} -> сводка; чужие данные насквозь.
"""
from __future__ import annotations

import json

from src.errors import EXIT_OK, ChevronError
import src.nodes.catalog as catalog
import src.nodes.color_metric as cm

NODE = "map_threads"
SOURCES = ("label", "color", "nearest")
OV_KEYS = ("label", "rgb", "thread")


def _cluster_rgb(item):
    """Цвет кластера: кортеж или [r, g, b] из трёх целых 0..255."""
    rgb = item.get("rgb") if isinstance(item, dict) else item
    ok = (isinstance(rgb, (tuple, list)) and len(rgb) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in rgb))
    if not ok:
        raise ChevronError("params.range", f"цвет кластера {rgb!r}")
    return (rgb[0], rgb[1], rgb[2])


def _check_override(ov):
    """Проверить переопределение; -> (label|None, rgb|None, thread 0..63)."""
    if not isinstance(ov, dict):
        raise ChevronError("params.range", f"переопределение {ov!r}")
    for key in ov:
        if key not in OV_KEYS:
            raise ChevronError("params.unknown", f"поле переопределения {key!r}")
    thread = ov.get("thread")
    if type(thread) is not int or not 0 <= thread < catalog.COUNT:
        raise ChevronError("params.range", f"нитка {thread!r}")
    label = ov.get("label")
    if label is not None and (type(label) is not int or label < 0):
        raise ChevronError("params.range", f"метка {label!r}")
    rgb = ov.get("rgb")
    if rgb is not None:
        rgb = _cluster_rgb(rgb)
    return label, rgb, thread


def map_clusters(palette, overrides=None, tab=None):
    """Палитра кластеров + переопределения -> строки ниток (по порядку)."""
    if not isinstance(palette, (list, tuple)):
        raise ChevronError("params.range", "палитра должна быть списком")
    if overrides is None:
        overrides = []
    if not isinstance(overrides, (list, tuple)):
        raise ChevronError("params.range", "переопределения должны быть списком")
    by_label, by_color = {}, {}
    for ov in overrides:
        label, rgb, thread = _check_override(ov)
        if label is not None:
            by_label[label] = thread
        if rgb is not None:
            by_color[rgb] = thread
    table = cm.table() if tab is None else tab
    rows = []
    for i, item in enumerate(palette):
        rgb = _cluster_rgb(item)
        if i in by_label:
            thread, source = by_label[i], "label"
        elif rgb in by_color:
            thread, source = by_color[rgb], "color"
        else:
            thread, source = table[cm.bucket(rgb)], "nearest"
        rows.append({"index": i, "cluster_rgb": list(rgb), "thread": thread,
                     "hex": catalog.hex_of(thread),
                     "name": catalog.name_of(thread), "source": source})
    return rows


def threads_summary(rows):
    """Сводка по строкам: какие нитки задействованы и сколько их."""
    threads = sorted({r["thread"] for r in rows})
    return {"threads": threads, "count": len(threads)}


def run(data):
    """Приём стенда: конверт {"node": "map_threads", ...} -> сводка JSON."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    rows = map_clusters(obj.get("palette"), obj.get("overrides"))
    summary = {"node": NODE, "rows": rows}
    summary.update(threads_summary(rows))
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
    """Самопроверка: ближайший подбор, точное совпадение, переопределения."""
    pal = [{"rgb": (255, 0, 0), "count": 5}, {"rgb": (255, 255, 255), "count": 3},
           {"rgb": (250, 4, 4), "count": 1}]
    mc = map_clusters
    base = mc(pal)
    lbl = map_clusters(pal, [{"label": 0, "rgb": None, "thread": 3}])
    col = map_clusters(pal, [{"label": None, "rgb": [250, 4, 4], "thread": 5}])
    env = json.dumps({"node": NODE, "palette": [[255, 0, 0], [0, 0, 0]],
                      "overrides": []}).encode("utf-8")
    out = json.loads(run(env).decode("utf-8"))
    bad = [("params.range", lambda: mc("нет")), ("params.range", lambda: mc([(1, 2)])),
           ("params.range", lambda: mc(pal, {"a": 1})),
           ("params.range", lambda: mc(pal, [{"thread": 64}])),
           ("params.range", lambda: mc(pal, [{"thread": True}])),
           ("params.range", lambda: mc(pal, [{"thread": 0, "label": -1}])),
           ("params.range", lambda: mc(pal, [{"thread": 0, "rgb": [9]}])),
           ("params.unknown", lambda: mc(pal, [{"thread": 0, "x": 1}])),
           ("params.range", lambda: mc(pal, ["нет"]))]
    checks = [
        base[0]["thread"] == catalog.by_name("Красный") and base[0]["source"] == "nearest",
        base[1]["thread"] == catalog.by_name("Белый") and base[1]["name"] == "Белый"
        and base[1]["hex"] == "FFFFFF",
        base[2]["thread"] == base[0]["thread"] and base[2]["index"] == 2,
        base[0]["name"] == "Красный" and base[0]["hex"] == "E02020",
        lbl[0]["thread"] == 3 and lbl[0]["source"] == "label"
        and lbl[1]["source"] == "nearest",
        col[2]["thread"] == 5 and col[2]["source"] == "color"
        and col[0]["source"] == "nearest",
        threads_summary(base) == {"threads": sorted([base[0]["thread"], base[1]["thread"]]),
                                  "count": 2},
        mc(pal, [{"label": 0, "rgb": [255, 255, 255], "thread": 3}])[0]["source"] == "label",
        out["node"] == NODE and out["count"] == 2 and out["rows"][1]["thread"]
        == catalog.by_name("Чёрный"),
        all(_raises(k, fn) for k, fn in bad),
        run(b"x") == b"x" and mc([]) == [],
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка map_threads: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
