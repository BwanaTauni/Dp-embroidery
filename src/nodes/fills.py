"""Реестр сменных заливок движка Chevron Stitch Renderer и образец Sample.

Образец Sample(u, v_px, k1, k2, extra) описывает одну точку внутри стежка:
u — вдоль стежка от -1 (вход иглы) до +1 (выход); v_px — смещение поперёк
оси стежка в пикселях; k1 — ключ зерна волокна, k2 — ключ зерна стежка
(целые); extra — множитель стратегии (по умолчанию 1.0). Поля доступны как
атрибуты и как индексы кортежа (sample[0]..sample[4]).

Стратегия заливки — класс с методами: name (строка) и samples(request,
layout) -> итератор/список образцов Sample. Новая заливка регистрируется
здесь и не трогает stitch.py (правило из контракта).

API реестра: register(name, cls) — добавить (повтор имени или пустое имя —
отказ params.invalid, класс без name/samples — params.invalid);
get(name) -> класс (неизвестное имя — params.unknown); names() -> кортеж имён
по алфавиту; clear() — очистить (для самопроверки).

Приём стенда: run(data) — конверт {"node": "fills", "sample": [u, v, k1, k2,
extra]} -> сводка JSON; чужие данные насквозь.
"""
from __future__ import annotations

import json

from src.errors import EXIT_OK, ChevronError

NODE = "fills"
REGISTRY = {}


class Sample:
    """Образец точки стежка: u, v_px, k1, k2, extra (по умолчанию 1.0)."""

    __slots__ = ("u", "v_px", "k1", "k2", "extra")

    def __init__(self, u, v_px, k1, k2, extra=1.0):
        if isinstance(extra, bool) or not isinstance(extra, (int, float)):
            raise ChevronError("params.range", f"extra={extra!r} не число")
        if not -1.0 <= float(u) <= 1.0:
            raise ChevronError("params.range", f"u={u!r} вне -1..1")
        if type(k1) is not int or type(k2) is not int:
            raise ChevronError("params.range", f"ключи зерна {k1!r}, {k2!r}")
        self.u = float(u)
        self.v_px = float(v_px)
        self.k1 = k1
        self.k2 = k2
        self.extra = float(extra)

    def __iter__(self):
        return iter((self.u, self.v_px, self.k1, self.k2, self.extra))

    def __getitem__(self, i):
        return (self.u, self.v_px, self.k1, self.k2, self.extra)[i]

    def __len__(self):
        return 5

    def __eq__(self, other):
        return isinstance(other, Sample) and tuple(self) == tuple(other)

    def __repr__(self):
        return (f"Sample({self.u!r}, {self.v_px!r}, {self.k1!r}, "
                f"{self.k2!r}, {self.extra!r})")


def register(name, cls):
    """Зарегистрировать заливку под именем name; -> cls."""
    if not isinstance(name, str) or not name.strip():
        raise ChevronError("params.invalid", f"пустое имя заливки {name!r}")
    if name in REGISTRY:
        raise ChevronError("params.invalid", f"заливка {name!r} уже есть")
    if not (hasattr(cls, "name") and callable(getattr(cls, "samples", None))):
        raise ChevronError("params.invalid", f"класс для {name!r} без name/samples")
    REGISTRY[name] = cls
    return cls


def get(name):
    """Класс заливки по имени; неизвестное имя — params.unknown."""
    if name not in REGISTRY:
        raise ChevronError("params.unknown", f"нет заливки {name!r}")
    return REGISTRY[name]


def names():
    """Имена зарегистрированных заливок по алфавиту."""
    return tuple(sorted(REGISTRY))


def clear():
    """Очистить реестр (для самопроверки и повторных запусков)."""
    REGISTRY.clear()


def run(data):
    """Приём стенда: конверт {"node": "fills", "sample": [...]} -> сводка."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    raw = obj.get("sample") or [0.0, 0.0, 0, 0]
    if not isinstance(raw, list) or len(raw) < 4:
        raise ChevronError("params.invalid", f"образец {raw!r}")
    s = Sample(*raw)
    summary = {"node": NODE, "names": list(names()), "u": s.u,
               "v_px": s.v_px, "k1": s.k1, "k2": s.k2, "extra": s.extra}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


class _Probe:
    """Пробная стратегия для самопроверки реестра."""

    name = "probe"

    def samples(self, request, layout):
        return [Sample(0.0, 0.0, 1, 1)]


def selftest():
    """Самопроверка: образец, регистрация, порядок имён, отказы."""
    clear()
    register("probe", _Probe)
    s = Sample(0.5, 1.5, 3, 4)
    env = json.dumps({"node": NODE, "sample": [-0.5, 2.0, 1, 2, 0.5]})
    out = json.loads(run(env.encode()).decode("utf-8"))
    bad = [(lambda: Sample(2.0, 0.0, 1, 1), "params.range"),
           (lambda: Sample(0.0, 0.0, 1.5, 1), "params.range"),
           (lambda: Sample(0.0, 0.0, 1, 1, "x"), "params.range"),
           (lambda: register("", _Probe), "params.invalid"),
           (lambda: register("probe", _Probe), "params.invalid"),
           (lambda: register("bad", object), "params.invalid"),
           (lambda: get("нет"), "params.unknown")]
    checks = [
        (s.u, s.v_px, s.k1, s.k2, s.extra) == (0.5, 1.5, 3, 4, 1.0),
        tuple(s) == (0.5, 1.5, 3, 4, 1.0) and len(s) == 5 and s[2] == 3,
        Sample(0.0, 0.0, 1, 1, 1.0) == Sample(0.0, 0.0, 1, 1),
        Sample(-1.0, 0.0, 0, 0).u == -1.0 and Sample(1.0, 0.0, 0, 0).u == 1.0,
        get("probe") is _Probe and names() == ("probe",),
        _Probe().samples({}, {}) == [Sample(0.0, 0.0, 1, 1)],
        out["node"] == NODE and out["u"] == -0.5 and out["extra"] == 0.5
        and out["names"] == ["probe"],
        all(_raises(k, fn) for fn, k in bad),
        REGISTRY == {"probe": _Probe},
    ]
    clear()
    checks.append(names() == tuple() and run(b"x") == b"x")
    ok = sum(1 for c in checks if c)
    print(f"самопроверка fills: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
