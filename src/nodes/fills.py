"""Общий образец заливки и реестр узоров."""

import importlib
import math
from collections.abc import Mapping

from src.errors import ChevronError


class Sample:
    __slots__ = ("u", "v_px", "k1", "k2", "extra")

    def __init__(self, u, v_px, k1, k2, extra=1.0):
        if type(u) not in (int, float) or not math.isfinite(u) or not -1 <= u <= 1:
            raise ChevronError("invalid_params", detail="u должен быть числом от -1 до 1.")
        if type(v_px) not in (int, float) or not math.isfinite(v_px):
            raise ChevronError("invalid_params", detail="v_px должен быть конечным числом.")
        if type(k1) is not int or type(k2) is not int:
            raise ChevronError("invalid_params", detail="Зёрна k1 и k2 должны быть целыми.")
        if type(extra) not in (int, float) or not math.isfinite(extra) or extra < 0:
            raise ChevronError("invalid_params", detail="extra должен быть неотрицательным числом.")
        self.u, self.v_px = float(u), float(v_px)
        self.k1, self.k2, self.extra = k1, k2, float(extra)

    def __iter__(self):
        return iter((self.u, self.v_px, self.k1, self.k2, self.extra))

    def __eq__(self, other):
        if isinstance(other, Sample): return tuple(self) == tuple(other)
        if isinstance(other, (tuple, list)): return tuple(self) == tuple(other)
        return NotImplemented

    def __repr__(self):
        return (f"Sample(u={self.u}, v_px={self.v_px}, k1={self.k1}, "
                f"k2={self.k2}, extra={self.extra})")


class FillStrategy:
    def sample(self, x, y, context=None):
        raise NotImplementedError("Стратегия должна реализовать sample(x, y, context).")


_REGISTRY = {}


def _name(name):
    if not isinstance(name, str) or not name.strip():
        raise ChevronError("invalid_params", detail="Имя узора должно быть непустым.")
    return name.strip().lower()


def register(name, strategy=None):
    key = _name(name)
    if strategy is None:
        return lambda value: register(key, value)
    if isinstance(strategy, type) and issubclass(strategy, FillStrategy):
        strategy = strategy()
    if not callable(getattr(strategy, "sample", None)) and not callable(strategy):
        raise ChevronError("invalid_params", detail="Узор должен предоставлять sample.")
    if key in _REGISTRY:
        raise ChevronError("invalid_params", detail=f"Узор уже зарегистрирован: {key}.")
    _REGISTRY[key] = strategy
    return strategy


def find(name):
    key = _name(name)
    if key not in _REGISTRY and key == "chevron_satin":
        try:
            importlib.import_module("src.nodes.fill_chevron")
        except ModuleNotFoundError as exc:
            if exc.name != "src.nodes.fill_chevron": raise
    return _REGISTRY.get(key)


def get(name):
    strategy = find(name)
    if strategy is None:
        raise ChevronError("invalid_params", detail=f"Неизвестный узор: {_name(name)}.")
    return strategy


def names():
    return tuple(sorted(_REGISTRY))


def _sample(value):
    if value is None or isinstance(value, Sample): return value
    if isinstance(value, Mapping):
        try: return Sample(**value)
        except TypeError as exc:
            raise ChevronError("invalid_params", detail="Неверные поля Sample.") from exc
    if isinstance(value, (tuple, list)) and len(value) in (4, 5): return Sample(*value)
    raise ChevronError("invalid_params", detail="Узор должен вернуть Sample или None.")


def sample(name, x, y, context=None):
    strategy = get(name)
    method = getattr(strategy, "sample", strategy)
    return _sample(method(x, y, context))


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Sample): return value
    if isinstance(value, str): return get(value)
    if isinstance(value, Mapping):
        if "strategy" in value: return register(value.get("name"), value["strategy"])
        if "name" in value and "x" in value and "y" in value:
            return sample(value["name"], value["x"], value["y"], value.get("context"))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return register(value[0], value[1])
    return _sample(value)


__all__ = ["Sample", "FillStrategy", "register", "find", "get", "names", "sample", "run"]
