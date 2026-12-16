"""Цветовая метрика движка Chevron Stitch Renderer: redmean и таблица 15 бит.

Расстояние redmean между двумя цветами RGB:
    rb = (r1 + r2) / 2
    d2 = (2 + rb/256)*dr^2 + 4*dg^2 + (2 + (255 - rb)/256)*db^2
    d  = sqrt(d2)
Оно ближе к человеческому восприятию, чем евклидово, и считается без
дробей в цикле, если сравнивать d2.

Таблица на 15 бит (32x32x32 = 32768 ячеек): цвет сжимается до 5 бит на
канал (старшие биты), для каждой ячейки заранее записан номер ближайшего
цвета каталога (0..63). Поиск ближайшей нитки тогда — одно обращение к
таблице. Таблица строится лениво и всегда одинаково (детерминированно).

Функции: redmean(a, b), dist2(a, b), bucket(color) -> 0..32767,
expand(index) -> (r, g, b), table() -> bytes из 32768 байт,
nearest_index(color, tab=None) -> 0..63. Отказы: цвет не из трёх целых
0..255 — params.range.

Приём стенда: run(data) — конверт {"node": "color_metric", "a": [r, g, b],
"b": [r, g, b]} -> сводка JSON; чужие данные насквозь.
"""
from __future__ import annotations

import json

from src.errors import EXIT_OK, ChevronError
import src.nodes.catalog as catalog

NODE = "color_metric"
TABLE_SIZE = 32768
_cached_table = None


def _check_rgb(color):
    """Цвет (r, g, b): три целых (не bool) 0..255 -> кортеж; иначе params.range."""
    ok = (isinstance(color, (tuple, list)) and len(color) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in color))
    if not ok:
        raise ChevronError("params.range", f"цвет {color!r}")
    return (color[0], color[1], color[2])


def dist2(a, b):
    """Квадрат расстояния redmean между цветами a и b (без корня)."""
    a, b = _check_rgb(a), _check_rgb(b)
    rb = (a[0] + b[0]) * 0.5
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return ((2.0 + rb / 256.0) * dr * dr + 4.0 * dg * dg
            + (2.0 + (255.0 - rb) / 256.0) * db * db)


def redmean(a, b):
    """Расстояние redmean между цветами a и b (число >= 0)."""
    return dist2(a, b) ** 0.5


def bucket(color):
    """Номер ячейки таблицы 15 бит для цвета: 5 старших бит на канал."""
    r, g, b = _check_rgb(color)
    return ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)


def _expand(cell):
    """Ячейка 0..32767 -> цвет 8 бит с растяжением 5 бит (v<<3)|(v>>2)."""
    r5, g5, b5 = (cell >> 10) & 31, (cell >> 5) & 31, cell & 31
    return ((r5 << 3) | (r5 >> 2), (g5 << 3) | (g5 >> 2), (b5 << 3) | (b5 >> 2))


def expand(index):
    """Ячейка таблицы 15 бит -> цвет (r, g, b): 5 бит растянуты до 8 бит."""
    if type(index) is not int or not 0 <= index < TABLE_SIZE:
        raise ChevronError("params.range", f"ячейка таблицы {index!r}")
    return _expand(index)


def table():
    """Таблица 32768 байт: ячейка -> номер ближайшего цвета каталога."""
    global _cached_table
    if _cached_table is None:
        rgbs = [catalog.rgb_of(i) for i in range(catalog.COUNT)]
        buf = bytearray(TABLE_SIZE)
        for cell in range(TABLE_SIZE):
            r, g, b = _expand(cell)
            best, bi = None, 0
            for i, (cr, cg, cb) in enumerate(rgbs):
                rb = (r + cr) * 0.5
                dr, dg, db = r - cr, g - cg, b - cb
                d = ((2.0 + rb / 256.0) * dr * dr + 4.0 * dg * dg
                     + (2.0 + (255.0 - rb) / 256.0) * db * db)
                if best is None or d < best:
                    best, bi = d, i
            buf[cell] = bi
        _cached_table = bytes(buf)
    return _cached_table


def nearest_index(color, tab=None):
    """Номер ближайшего цвета каталога (0..63) по таблице 15 бит."""
    tab = table() if tab is None else tab
    return tab[bucket(color)]


def run(data):
    """Приём стенда: конверт {"node": "color_metric", "a": .., "b": ..}."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    summary = {"node": NODE, "table_size": TABLE_SIZE}
    if "a" in obj:
        a = _check_rgb(obj["a"])
        summary["bucket"] = bucket(a)
        summary["nearest"] = nearest_index(a)
        summary["nearest_hex"] = catalog.hex_of(summary["nearest"])
        if "b" in obj:
            b = _check_rgb(obj["b"])
            summary["distance"] = round(redmean(a, b), 6)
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
    """Самопроверка: расстояние, ячейки, растяжение, таблица, отказы."""
    w, k = (255, 255, 255), (0, 0, 0)
    red, red2 = (255, 0, 0), (255, 1, 0)
    tab = table()
    checks = [
        redmean(w, w) == 0.0 and redmean(k, k) == 0.0,
        redmean(w, k) > 700 and round(redmean(w, k), 3) == 764.834,
        redmean(red, red2) == 2.0,
        redmean(red, k) == redmean(k, red),
        bucket((255, 255, 255)) == 32767 and bucket((0, 0, 0)) == 0,
        bucket((255, 0, 0)) == 31 << 10 and bucket((0, 255, 0)) == 31 << 5,
        expand(0) == (0, 0, 0) and expand(32767) == (255, 255, 255),
        expand(bucket((136, 136, 136))) == (140, 140, 140)
        and expand(bucket((8, 8, 8))) == (8, 8, 8),
        len(tab) == TABLE_SIZE and set(tab) <= set(range(64)),
        nearest_index(w, tab) == catalog.by_name("Белый"),
        nearest_index(k, tab) == catalog.by_name("Чёрный"),
        nearest_index(red, tab) == catalog.by_name("Красный"),
        all(catalog.rgb_of(tab[bucket(c)]) == tuple(c) for c in (w, k)),
        tab == table(),
        _raises("params.range", lambda: redmean((256, 0, 0), w)),
        _raises("params.range", lambda: bucket((0, -1, 0))),
        _raises("params.range", lambda: expand(TABLE_SIZE)),
        _raises("params.range", lambda: nearest_index((0, 0))),
    ]
    env = json.dumps({"node": NODE, "a": [255, 0, 0], "b": [0, 0, 0]}).encode()
    out = json.loads(run(env).decode("utf-8"))
    checks.append(out["node"] == NODE and out["distance"] > 200
                  and out["nearest_hex"] == "E02020" and out["bucket"] == 31 << 10)
    checks.append(run(b"q") == b"q")
    ok = sum(1 for c in checks if c)
    print(f"самопроверка color_metric: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
