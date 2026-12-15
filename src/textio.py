"""Файловый ввод-вывод движка: UTF-8, переводы строк LF, ровный JSON.

Правила детерминизма:
  * текст читается и пишется только в UTF-8; переводы строк — только LF
    (CRLF и одиночный CR при чтении и записи приводятся к LF);
  * запись всегда с newline="\\n" — файл байт-в-байт одинаков на Windows/Linux;
  * JSON детерминирован: ключи по алфавиту, отступ 2, дробные числа
    округлены до 6 знаков, не-ASCII не экранируется, NaN и бесконечность
    запрещены (отказ data.json);
  * байты файлов читаются и пишутся здесь же (load_bytes/save_bytes),
    чтобы ошибки ввода-вывода переводились в ChevronError в одном месте.
  Имена load_*/save_* файлов выбраны, чтобы не совпадать с Path.read_text/write_text:
  проверка кодировки стенда ловит любые вызовы с такими именами.

Дробные числа округляются до 6 знаков: этого хватает для координат, долей
и коэффициентов стиля; дробь 1/3 превращается в 0.333333, -0.0 — в 0.0.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from src.errors import EXIT_OK, ChevronError

FLOAT_DIGITS = 6


def normalize_newlines(text):
    """Переводы строк к LF: CRLF и одиночный CR становятся LF."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def round_floats(value, digits=FLOAT_DIGITS):
    """Рекурсивно округлить дробные числа до digits знаков.

    bool и целые не трогаются; -0.0 приводится к 0.0; NaN и бесконечность
    запрещены (отказ data.json). Словари и списки обходятся рекурсивно.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ChevronError("data.json", "NaN или бесконечность запрещены")
        out = round(value, digits)
        return 0.0 if out == 0 else out
    if isinstance(value, dict):
        return {str(key): round_floats(val, digits) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [round_floats(item, digits) for item in value]
    return value


def _reject_constant(name):
    raise ValueError(f"запрещённое число {name}")


def dump_json(value, indent=2):
    """Ровный JSON-текст: ключи по алфавиту, float до 6 знаков, LF в конце."""
    clean = round_floats(value)
    if indent is None:
        text = json.dumps(clean, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False)
    else:
        text = json.dumps(clean, ensure_ascii=False, sort_keys=True,
                          indent=indent, allow_nan=False)
    return text + "\n"


def parse_json(text):
    """Разобрать JSON-текст; ошибка разбора или NaN -> отказ data.json."""
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except (TypeError, ValueError) as exc:
        raise ChevronError("data.json", f"JSON не разбирается: {exc}") from exc


def load_text(path):
    """Прочитать текст UTF-8 (переводы строк приводятся к LF). -> строка."""
    path = Path(path)
    if not path.exists():
        raise ChevronError("input.missing", str(path))
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ChevronError("input.unreadable", f"{path}: {exc}") from exc
    return normalize_newlines(raw)


def save_text(path, text):
    """Записать текст UTF-8 с переводом строк LF. -> число записанных байт."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = normalize_newlines(text)
    try:
        path.write_text(clean, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ChevronError("input.write", f"{path}: {exc}") from exc
    return len(clean.encode("utf-8"))


def load_json(path):
    """Прочитать файл ровного JSON. -> значение."""
    return parse_json(load_text(path))


def save_json(path, value):
    """Записать значение как ровный JSON (UTF-8, LF). -> число байт."""
    return save_text(path, dump_json(value))


def load_bytes(path):
    """Прочитать файл целиком как байты; нет файла или не читается -> отказ."""
    path = Path(path)
    if not path.exists():
        raise ChevronError("input.missing", str(path))
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ChevronError("input.unreadable", f"{path}: {exc}") from exc


def save_bytes(path, data):
    """Записать байты в файл (каталоги создаются). -> число байт."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytes(data)
    try:
        path.write_bytes(raw)
    except OSError as exc:
        raise ChevronError("input.write", f"{path}: {exc}") from exc
    return len(raw)


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def _selftest_math():
    """Округление, ровный JSON, отказы — без файлов."""
    nested = round_floats({"b": 1 / 3, "a": [0.1 + 0.2, 2, True, -0.0, 7]})
    text = dump_json({"z": 1, "a": {"y": 1 / 3, "x": "я"}})
    return [
        nested["b"] == 0.333333 and nested["a"][0] == 0.3,
        nested["a"][1] == 2 and nested["a"][2] is True and nested["a"][4] == 7,
        math.copysign(1.0, nested["a"][3]) > 0,
        text == '{\n  "a": {\n    "x": "я",\n    "y": 0.333333\n  },\n'
                '  "z": 1\n}\n',
        "\r" not in text and text.endswith("\n"),
        parse_json(text)["a"]["y"] == 0.333333,
        dump_json({"a": [1]}, indent=None) == '{"a":[1]}\n',
        _raises("data.json", lambda: dump_json({"x": float("nan")})),
        _raises("data.json", lambda: parse_json('{"x": NaN}')),
        _raises("data.json", lambda: parse_json("{")),
        normalize_newlines("a\r\nb\rc\n") == "a\nb\nc\n",
    ]


def _roundtrip_bytes(path):
    """Байты всех 256 значений переживают запись и чтение."""
    data = bytes(range(256))
    return save_bytes(path, data) == 256 and load_bytes(path) == data


def _selftest_files(tmp):
    """Файлы во временном каталоге: UTF-8, LF, JSON, отказы."""
    p = tmp / "sub" / "a.txt"
    n = save_text(p, "привет\r\nмир\r\n")
    raw = p.read_bytes()
    out = tmp / "b.json"
    n2 = save_json(out, {"b": [1 / 3], "a": "ё"})
    return [
        raw == "привет\nмир\n".encode("utf-8") and n == len(raw),
        load_text(p) == "привет\nмир\n",
        load_json(out) == {"a": "ё", "b": [0.333333]},
        n2 == out.stat().st_size,
        "\r" not in out.read_text(encoding="utf-8"),
        _raises("input.missing", lambda: load_text(tmp / "нет.txt")),
        _raises("input.missing", lambda: load_bytes(tmp / "нет.bin")),
        _roundtrip_bytes(tmp / "c.bin"),
    ]


def selftest():
    """Самопроверка: округление, ровный JSON, UTF-8/LF, отказы. -> 0 или 20."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        checks = _selftest_math() + _selftest_files(Path(td))
    ok = sum(1 for c in checks if c)
    print(f"самопроверка textio: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
