"""Проверка запроса v1, размеров, замен и объединение стиля."""

import json
import math
from collections.abc import Mapping

from src.errors import ChevronError

DEFAULT_STYLE = {
    "taper_p": 2.2, "taper_q": 0.65, "puncture_k": 0.35,
    "ambient": 0.52, "diffuse": 0.48, "sheen": 0.22, "spec_exp": 6.0,
    "fiber_amp": 0.06, "stitch_amp": 0.07, "gap_thread": 0.34,
    "gap_bg": 0.30, "min_half_px": 0.5,
}
STYLE_RANGES = {
    "taper_p": (1.0, 6.0), "taper_q": (0.1, 2.0), "puncture_k": (0.0, 1.0),
    "ambient": (0.0, 1.0), "diffuse": (0.0, 1.0), "sheen": (0.0, 1.0),
    "spec_exp": (1.0, 32.0), "fiber_amp": (0.0, 1.0), "stitch_amp": (0.0, 1.0),
    "gap_thread": (0.0, 1.0), "gap_bg": (0.0, 1.0), "min_half_px": (0.05, 3.0),
}
DEFAULT_COLORS = 16
DEFAULT_FIT = "contain"


class Params(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __getitem__(self, key):
        if key == "v" and key not in self and "version" in self:
            key = "version"
        if key == "version" and key not in self and "v" in self:
            key = "v"
        return super().__getitem__(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def _mapping(value, detail):
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ChevronError("invalid_params", detail=detail)
    return dict(value)


def _version(value):
    if type(value) is int and value == 1:
        return 1
    if isinstance(value, str) and value.lower() in ("1", "v1", "1.0"):
        return 1
    raise ChevronError("invalid_request", detail="Нужна версия запроса v1.")


def validate_style(value):
    result = {}
    for key, number in _mapping(value, "Стиль должен быть объектом.").items():
        if key not in STYLE_RANGES:
            raise ChevronError("invalid_style", detail=f"Неизвестный параметр стиля: {key}.")
        low, high = STYLE_RANGES[key]
        if type(number) not in (int, float) or not math.isfinite(number):
            raise ChevronError("invalid_style", detail=f"Параметр {key} должен быть числом.")
        if not low <= number <= high:
            raise ChevronError("invalid_style", detail=f"Параметр {key}: от {low} до {high}.")
        result[key] = float(number)
    return result


def merge_style(request=None, style=None, overrides=None):
    request = _mapping(request, "Запрос должен быть объектом.")
    if request and not any(key in request for key in ("stitch", "style", "calibration")):
        if set(request).issubset(DEFAULT_STYLE):
            style = dict(request, **_mapping(style, "Стиль должен быть объектом."))
    stitch = _mapping(request.get("stitch"), "Параметры стежка должны быть объектом.")
    calibration = _mapping(stitch.get("calibration", request.get("calibration")),
                           "Калибровка должна быть объектом.")
    result = dict(DEFAULT_STYLE)
    result.update(validate_style(request.get("style")))
    result.update(validate_style(stitch.get("style")))
    result.update(validate_style(style))
    result.update(validate_style(calibration.get("overrides")))
    result.update(validate_style(overrides))
    return result


def _colors(request):
    values = [request[key] for key in ("colors", "n_colors", "color_count", "threads")
              if key in request and not isinstance(request[key], Mapping)]
    if not values:
        return DEFAULT_COLORS
    if any(type(value) is not int or not 1 <= value <= 16 for value in values):
        raise ChevronError("invalid_params", detail="Число цветов должно быть от 1 до 16.")
    if len(set(values)) != 1:
        raise ChevronError("invalid_params", detail="Укажите одно число цветов.")
    return values[0]


def _size(request):
    size = request.get("size")
    if isinstance(size, Mapping):
        size = (size.get("width", request.get("width")), size.get("height", request.get("height")))
    elif isinstance(size, (tuple, list)) and len(size) == 2:
        size = tuple(size)
    elif size is not None:
        raise ChevronError("invalid_size", detail="Размер должен содержать ширину и высоту.")
    else:
        size = (request.get("width"), request.get("height"))
    for value in size:
        if value is not None and (type(value) is not int or value <= 0):
            raise ChevronError("invalid_size", detail="Ширина и высота должны быть положительными.")
    return size


def _fit(request):
    fit = request.get("fit", DEFAULT_FIT)
    if isinstance(fit, Mapping):
        fit = fit.get("mode", DEFAULT_FIT)
    if not isinstance(fit, str) or fit.lower() not in ("contain", "cover", "stretch"):
        raise ChevronError("invalid_params", detail="Режим: contain, cover или stretch.")
    return fit.lower()


def extract_overrides(request):
    stitch = _mapping(request.get("stitch"), "Параметры стежка должны быть объектом.")
    threads = request.get("threads") if isinstance(request.get("threads"), Mapping) else {}
    palette = request.get("palette") if isinstance(request.get("palette"), Mapping) else {}
    for source in (request, stitch, threads, palette):
        if source.get("overrides") is not None:
            value = source["overrides"]
            if not isinstance(value, (Mapping, tuple, list)):
                raise ChevronError("invalid_params",
                                   detail="Замены должны быть списком или объектом.")
            return value
    return None


def parse_request(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            value = bytes(value).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ChevronError("invalid_json", detail="Запрос должен быть в UTF-8.") from exc
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError) as exc:
            raise ChevronError("invalid_json", detail="Неверный JSON запроса.") from exc
    if not isinstance(value, Mapping):
        raise ChevronError("invalid_request", detail="Запрос должен быть объектом.")
    keys = [key for key in ("version", "v", "schema_version") if key in value]
    if not keys or len({_version(value[key]) for key in keys}) != 1:
        raise ChevronError("invalid_request", detail="Нужна версия запроса v1.")
    result = Params(value)
    result["version"] = 1
    result["colors"] = _colors(value)
    result["fit"] = _fit(value)
    width, height = _size(value)
    if width is not None: result["width"] = width
    if height is not None: result["height"] = height
    result["style"] = merge_style(value)
    stitch = _mapping(value.get("stitch"), "Параметры стежка должны быть объектом.")
    stitch["style"] = dict(result["style"])
    result["stitch"] = stitch
    result["overrides"] = extract_overrides(value)
    return result


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return parse_request(value)


validate_request = parse_request
normalize_request = parse_request
__all__ = ["DEFAULT_STYLE", "STYLE_RANGES", "DEFAULT_COLORS", "DEFAULT_FIT", "Params",
           "validate_style", "merge_style", "extract_overrides", "parse_request",
           "validate_request", "normalize_request", "run"]
