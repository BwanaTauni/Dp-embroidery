"""Разделение цветов методом медианного сечения (median cut), детерминированно.

На вход — гистограмма цветов: словарь {(r, g, b): число пикселей}. Коробка
списка цветов делится пополам, пока коробок меньше, чем нужно цветов (K).
Каждый шаг: берётся коробка с наибольшим числом пикселей (при равенстве —
с меньшим порядковым номером), в ней выбирается канал с наибольшим разбросом
(при равенстве — R, затем G, затем B), цвета сортируются по этому каналу
и по (r, g, b), коробка режется там, где накопленное число пикселей впервые
достигает половины. Коробка из одного цвета не режется.

Итог: список кластеров {"rgb": (r, g, b), "count": n}, отсортированный
по (rgb, -count), — порядок не зависит от порядка входа.

Приём стенда: run(data) возвращает чужие данные насквозь без изменений.
"""
from __future__ import annotations

from src.errors import EXIT_OK, ChevronError

NODE = "median_cut"


def histogram(pixels):
    """Пиксели (последовательность троек r, g, b) -> {(r, g, b): число}."""
    counts = {}
    n = len(pixels) // 3
    for i in range(n):
        key = (pixels[3 * i], pixels[3 * i + 1], pixels[3 * i + 2])
        counts[key] = counts.get(key, 0) + 1
    return counts


def _total(box):
    """Суммарное число пикселей в коробке."""
    return sum(c for _, c in box)


def _pick(boxes):
    """Номер коробки для деления: больше пикселей, при равенстве — меньший номер."""
    best_i, best_n = -1, -1
    for i, box in enumerate(boxes):
        if len(box) < 2:
            continue
        n = _total(box)
        if n > best_n:
            best_i, best_n = i, n
    return best_i


def _channel(box):
    """Канал с наибольшим разбросом: 0=R, 1=G, 2=B (при равенстве меньший)."""
    best_ch, best_range = 0, -1
    for ch in range(3):
        vals = [key[ch] for key, _ in box]
        rng = max(vals) - min(vals)
        if rng > best_range:
            best_ch, best_range = ch, rng
    return best_ch


def _split_box(box):
    """Разрезать коробку на две по медиане числа пикселей. -> (левая, правая)."""
    ch = _channel(box)
    box = sorted(box, key=lambda e: (e[0][ch], e[0]))
    total = _total(box)
    acc, cut = 0, 1
    for j, (_, c) in enumerate(box):
        acc += c
        if acc * 2 >= total:
            cut = j + 1
            break
    cut = min(max(cut, 1), len(box) - 1)
    return box[:cut], box[cut:]


def _centroid(box):
    """Средний цвет коробки с округлением к ближайшему целому."""
    total = _total(box)
    cols = []
    for ch in range(3):
        s = sum(key[ch] * c for key, c in box)
        cols.append((s * 2 + total) // (2 * total))
    return tuple(cols)


def split(hist, k):
    """Гистограмма и число цветов K (1..) -> кластеры [{"rgb", "count"}]."""
    if type(k) is not int or k < 1:
        raise ChevronError("params.range", f"число цветов {k!r}")
    if not hist:
        return []
    boxes = [[(tuple(key), int(c)) for key, c in sorted(hist.items())]]
    while len(boxes) < k:
        i = _pick(boxes)
        if i < 0:
            break
        left, right = _split_box(boxes[i])
        boxes[i:i + 1] = [left, right]
    clusters = [{"rgb": _centroid(b), "count": _total(b)} for b in boxes]
    clusters.sort(key=lambda c: (c["rgb"], -c["count"]))
    return clusters


def run(data):
    """Приём стенда: median_cut — вспомогательный шаг, данные насквозь."""
    return bytes(data)


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: гистограмма, деление по медиане, порядок, отказы."""
    hist = {(0, 0, 0): 10, (255, 255, 255): 10}
    two = split(hist, 2)
    hist4 = {(0, 0, 0): 5, (10, 0, 0): 5, (200, 0, 0): 5, (255, 0, 0): 5}
    four = split(hist4, 4)
    hist8 = {(10 * i, 0, 0): 1 for i in range(8)}
    many = split(hist8, 3)
    checks = [
        histogram(bytes([1, 2, 3, 1, 2, 3, 4, 5, 6]))
        == {(1, 2, 3): 2, (4, 5, 6): 1},
        histogram(b"") == {},
        split(hist, 1) == [{"rgb": (128, 128, 128), "count": 20}],
        two == [{"rgb": (0, 0, 0), "count": 10},
                {"rgb": (255, 255, 255), "count": 10}],
        len(four) == 4 and [c["rgb"] for c in four]
        == [(0, 0, 0), (10, 0, 0), (200, 0, 0), (255, 0, 0)],
        len(many) == 3 and sum(c["count"] for c in many) == 8,
        split(hist, 5) == two,
        split({}, 3) == [],
        split(hist, 2) == split(dict(reversed(list(hist.items()))), 2),
        _raises("params.range", lambda: split(hist, 0)),
        _raises("params.range", lambda: split(hist, True)),
        run(b"abc") == b"abc",
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка median_cut: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
