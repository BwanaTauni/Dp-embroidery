"""Встроенный каталог 64 классических цветов пряжи движка Chevron Stitch.

Палитра фиксирована: 64 цвета, у каждого короткое название по-русски и
шестнадцатеричный код RRGGBB. Любые два цвета различаются по метрике redmean
не меньше чем на MIN_DISTANCE = 24 — проверено перебором всех пар (2016 пар).
Порядок записи постоянен: индекс 0..63 — это и есть номер цвета каталога.

Функции: colors() — копия списка записей словарями; hex_of(index) — строка
«RRGGBB»; rgb_of(index) — кортеж (r, g, b); by_name(name) — номер цвета по
названию без учёта регистра. Отказы: индекс вне 0..63 или не целое —
params.range; неизвестное название — params.unknown.

Приём стенда: run(data) — конверт {"node": "catalog", "index": k} (или
{"node": "catalog", "name": "..."} или {"node": "catalog"}) -> сводка JSON;
чужие данные возвращаются насквозь без изменений.
"""
from __future__ import annotations

import json

from src.errors import EXIT_OK, ChevronError

NODE = "catalog"
MIN_DISTANCE = 24.0
RAW = (
    ("Белый", "FFFFFF"), ("Слоновая кость", "FFF4DC"), ("Кремовый", "F2DDB0"),
    ("Светло-серый", "C8C8C8"), ("Серый", "8E8E8E"), ("Тёмно-серый", "555555"),
    ("Угольный", "2E2E2E"), ("Чёрный", "000000"),
    ("Пудровый", "F0B4C0"), ("Розовый", "FF6FA0"), ("Малиновый", "D81B60"),
    ("Фуксия", "C2189A"),
    ("Красный", "E02020"), ("Алый", "FF5A3C"), ("Бордовый", "7A1024"),
    ("Винный", "5C1A3A"),
    ("Коралловый", "FF8A70"), ("Оранжевый", "FF8C00"), ("Морковный", "E8641C"),
    ("Терракотовый", "C05A3C"), ("Шоколадный", "6B3A1E"), ("Кофейный", "8A6240"),
    ("Бежевый", "D8C09A"), ("Песочный", "C8A878"),
    ("Лимонный", "FFF01F"), ("Жёлтый", "F5D000"), ("Золотой", "D4A017"),
    ("Горчичный", "B08A2E"),
    ("Салатовый", "B4E060"), ("Мятный", "7ADCC0"), ("Травяной", "4CA22E"),
    ("Оливковый", "7A7A20"), ("Изумрудный", "109A5A"), ("Тёмно-зелёный", "145A30"),
    ("Хвойный", "0E3B28"), ("Болотный", "55602C"),
    ("Бирюзовый", "18B8C0"), ("Морская волна", "1E8A96"), ("Аквамарин", "40C8D8"),
    ("Тёмно-бирюзовый", "0C5A66"),
    ("Голубой", "A8D8F8"), ("Небесный", "5AAAE8"), ("Васильковый", "2E5CC0"),
    ("Кобальтовый", "1040A0"), ("Синий", "1E30C8"), ("Индиго", "2A2A6E"),
    ("Тёмно-синий", "101E4A"), ("Ультрамарин", "3A4AE0"),
    ("Лавандовый", "C8A8E8"), ("Сиреневый", "9A6AC8"), ("Фиолетовый", "6A2CA8"),
    ("Пурпурный", "8A1060"), ("Сливовый", "4A1E5A"), ("Баклажан", "2E1438"),
    ("Хаки", "8A8A50"), ("Чайный", "9A7A3C"), ("Каштановый", "8A3A1C"),
    ("Медный", "D07A3C"), ("Бронзовый", "8A6020"), ("Кирпичный", "B03A28"),
    ("Гранатовый", "9A1A3C"), ("Лаймовый", "9AD81E"), ("Лазурный", "1E7AD8"),
    ("Розовый кварц", "E8A0A8"),
)
COUNT = len(RAW)


def _check(index):
    """Номер цвета: целое (не bool) в пределах 0..COUNT-1, иначе params.range."""
    if type(index) is not int or not 0 <= index < COUNT:
        raise ChevronError("params.range", f"номер цвета {index!r}")
    return index


def colors():
    """Копия каталога: список словарей {'index', 'name', 'hex', 'rgb'}."""
    out = []
    for i, (name, hx) in enumerate(RAW):
        rgb = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
        out.append({"index": i, "name": name, "hex": hx, "rgb": rgb})
    return out


def hex_of(index):
    """Шестнадцатеричный код цвета каталога «RRGGBB» (заглавные буквы)."""
    return RAW[_check(index)][1]


def rgb_of(index):
    """Кортеж (r, g, b) цвета каталога."""
    hx = hex_of(index)
    return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))


def name_of(index):
    """Название цвета каталога по-русски."""
    return RAW[_check(index)][0]


def by_name(name):
    """Номер цвета по названию (без учёта регистра и лишних пробелов)."""
    if not isinstance(name, str) or not name.strip():
        raise ChevronError("params.unknown", f"название цвета {name!r}")
    key = " ".join(name.split()).casefold()
    for i, (nm, _) in enumerate(RAW):
        if nm.casefold() == key:
            return i
    raise ChevronError("params.unknown", f"нет цвета с названием {name!r}")


def _dist(a, b):
    """Расстояние redmean между двумя (r, g, b), число с плавающей точкой."""
    rb = (a[0] + b[0]) / 2.0
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return ((2.0 + rb / 256.0) * dr * dr + 4.0 * dg * dg
            + (2.0 + (255.0 - rb) / 256.0) * db * db) ** 0.5


def min_distance():
    """Наименьшее расстояние redmean по всем парам цветов каталога."""
    rgbs = [rgb_of(i) for i in range(COUNT)]
    best = None
    for i in range(COUNT):
        for j in range(i + 1, COUNT):
            d = _dist(rgbs[i], rgbs[j])
            best = d if best is None or d < best else best
    return best if best is not None else 0.0


def run(data):
    """Приём стенда: конверт {"node": "catalog", ...} -> сводка JSON."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    if "index" in obj:
        item = colors()[_check(obj["index"])]
    elif "name" in obj:
        item = colors()[by_name(obj["name"])]
    else:
        item = None
    summary = {"node": NODE, "count": COUNT,
               "min_distance": round(min_distance(), 6),
               "first": RAW[0][1], "last": RAW[-1][1]}
    if item is not None:
        summary.update({"index": item["index"], "name": item["name"],
                        "hex": item["hex"], "rgb": list(item["rgb"])})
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
    """Самопроверка: размер, уникальность, разнос цветов, поиск, отказы."""
    cols = colors()
    hexes = [c["hex"] for c in cols]
    env = json.dumps({"node": NODE, "index": 0}).encode("utf-8")
    out0 = json.loads(run(env).decode("utf-8"))
    env = json.dumps({"node": NODE, "name": "Чёрный"}).encode("utf-8")
    out7 = json.loads(run(env).decode("utf-8"))
    empty = json.loads(run(b'{"node": "catalog"}').decode("utf-8"))
    checks = [
        COUNT == 64 and len(cols) == 64 and len(set(hexes)) == 64,
        all(len(h) == 6 and h == h.upper() for h in hexes),
        all(c["index"] == i and len(c["name"]) > 0 for i, c in enumerate(cols)),
        hex_of(0) == "FFFFFF" and hex_of(63) == "E8A0A8",
        rgb_of(0) == (255, 255, 255) and rgb_of(7) == (0, 0, 0),
        name_of(0) == "Белый" and by_name("белый") == 0,
        by_name("  Розовый   кварц ") == 63 and by_name("МАЛИНОВЫЙ") == 10,
        min_distance() >= MIN_DISTANCE,
        _raises("params.range", lambda: hex_of(-1)),
        _raises("params.range", lambda: hex_of(64)),
        _raises("params.range", lambda: rgb_of(True)),
        _raises("params.unknown", lambda: by_name("нет такого")),
        _raises("params.unknown", lambda: by_name("")),
        out0["node"] == NODE and out0["count"] == 64 and out0["hex"] == "FFFFFF"
        and out0["index"] == 0 and out0["min_distance"] >= MIN_DISTANCE,
        out7["index"] == 7 and out7["name"] == "Чёрный",
        empty.get("name") is None and empty["last"] == "E8A0A8",
        run(b"x") == b"x",
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка catalog: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
