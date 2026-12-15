"""Текст в UTF-8 с LF и стабильный JSON для движка."""

import json
import math
from pathlib import Path

from src.errors import ChevronError


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _read_utf8(path: str | Path) -> str:
    """Прочитать UTF-8 и привести переводы строк к LF."""
    try:
        with open(path, "r", encoding="utf-8", newline="\n") as file:
            return _normalize(file.read())
    except (OSError, UnicodeError) as exc:
        code = "input_not_found" if isinstance(exc, FileNotFoundError) else "input_read"
        raise ChevronError(code, detail=str(exc)) from exc


def read_text(path: str | Path) -> str:
    """Прочитать текст в UTF-8 с переводами строк LF."""
    return _read_utf8(path)


def _write_utf8(path: str | Path, text: str) -> int:
    """Записать UTF-8; перевод строк всегда LF."""
    if not isinstance(text, str):
        raise TypeError("Текст должен быть строкой")
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as file:
            return file.write(_normalize(text))
    except (OSError, UnicodeError) as exc:
        raise ChevronError("output_write", detail=str(exc)) from exc


def write_text(path: str | Path, text: str) -> int:
    """Записать текст в UTF-8 с переводами строк LF."""
    return _write_utf8(path, text)


def read_bytes(path: str | Path) -> bytes:
    """Прочитать байты без изменений."""
    try:
        with open(path, "rb") as file:
            return file.read()
    except OSError as exc:
        code = "input_not_found" if isinstance(exc, FileNotFoundError) else "input_read"
        raise ChevronError(code, detail=str(exc)) from exc


def write_bytes(path: str | Path, data: bytes) -> int:
    """Записать байты без изменений."""
    try:
        with open(path, "wb") as file:
            return file.write(data)
    except OSError as exc:
        raise ChevronError("output_write", detail=str(exc)) from exc


def round_floats(value):
    """Округлить дробные числа до 6 знаков, включая вложенные значения."""
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Дробное число должно быть конечным")
        result = round(value, 6)
        return 0.0 if result == 0 else result
    if isinstance(value, dict):
        return {key: round_floats(item) for key, item in value.items()}
    if isinstance(value, list):
        return [round_floats(item) for item in value]
    if isinstance(value, tuple):
        return tuple(round_floats(item) for item in value)
    return value


def dumps_json(value, *, indent=None, sort_keys=True, ensure_ascii=False) -> str:
    """Сделать стабильный JSON: порядок ключей, UTF-8 и 6 знаков."""
    separators = (",", ":") if indent is None else (",", ": ")
    return json.dumps(round_floats(value), ensure_ascii=ensure_ascii,
                      sort_keys=sort_keys, separators=separators,
                      indent=indent, allow_nan=False)


def loads_json(text: str):
    """Разобрать JSON без изменения входных чисел."""
    return json.loads(text)


def read_json(path: str | Path):
    """Прочитать JSON из файла; ошибка формата имеет код 3."""
    text = _read_utf8(path)
    try:
        return loads_json(text)
    except json.JSONDecodeError as exc:
        raise ChevronError("invalid_json", exit_code=3, detail=str(exc)) from exc


def write_json(path: str | Path, value, *, indent=None) -> int:
    """Записать стабильный JSON с завершающим LF."""
    return _write_utf8(path, dumps_json(value, indent=indent) + "\n")


def canonical_json_bytes(value) -> bytes:
    """Вернуть стабильный JSON в UTF-8 без завершающего LF."""
    return dumps_json(value).encode("utf-8")


canonical_json = dumps_json
json_dumps = dumps_json
json_loads = loads_json

__all__ = ["read_text", "write_text", "read_bytes", "write_bytes", "round_floats",
           "dumps_json", "loads_json", "read_json", "write_json", "canonical_json",
           "canonical_json_bytes", "json_dumps", "json_loads"]
