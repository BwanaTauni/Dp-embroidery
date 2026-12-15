"""Разбор путей SVG: абсолютные и относительные команды."""

import re
from typing import NamedTuple

from src.errors import ChevronError
from src.nodes.svg_arc import arc_to_cubics

_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4,
          "Q": 4, "T": 2, "A": 7, "Z": 0}


class PathCommand(NamedTuple):
    command: str
    args: tuple[float, ...]


def _bad(detail):
    raise ChevronError("invalid_params", detail=detail)


def _skip(text, pos):
    while pos < len(text) and (text[pos].isspace() or text[pos] == ","):
        pos += 1
    return pos


def _number(text, pos):
    pos = _skip(text, pos)
    match = _NUMBER.match(text, pos)
    if not match:
        _bad("В пути SVG ожидалось число.")
    return float(match.group()), match.end()


def _arguments(text, pos, command):
    args = []
    for index in range(_ARITY[command]):
        if command == "A" and index in (3, 4):
            pos = _skip(text, pos)
            if pos >= len(text) or text[pos] not in "01":
                _bad("Флаги дуги SVG должны быть 0 или 1.")
            args.append(float(text[pos]))
            pos += 1
        else:
            value, pos = _number(text, pos)
            args.append(value)
    return tuple(args), pos


def _absolute(command, args, current, relative):
    if not relative:
        return args
    x, y = current
    if command == "H":
        return (x + args[0],)
    if command == "V":
        return (y + args[0],)
    values = list(args)
    start = 5 if command == "A" else 0
    for index in range(start, len(values), 2):
        values[index] += x
        values[index + 1] += y
    return tuple(values)


def _endpoint(command, args, current):
    if command == "H":
        return args[0], current[1]
    if command == "V":
        return current[0], args[0]
    return args[-2], args[-1]


def parse_path(data):
    """Вернуть команды с абсолютными координатами; повтор M становится L."""
    if isinstance(data, bytes):
        try:
            data = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            _bad(f"Путь SVG не в UTF-8: {exc}")
    if not isinstance(data, str):
        _bad("Путь SVG должен быть строкой.")
    pos, command, current, start = 0, None, (0.0, 0.0), (0.0, 0.0)
    result = []
    while True:
        pos = _skip(data, pos)
        if pos >= len(data):
            break
        if data[pos].isalpha():
            command = data[pos]
            pos += 1
            if command.upper() not in _ARITY:
                _bad(f"Неизвестная команда SVG: {command}.")
            if command.upper() == "Z":
                result.append(PathCommand("Z", ()))
                current, command = start, None
                continue
        elif command is None:
            _bad("Путь SVG должен начинаться с M.")
        upper = command.upper()
        if not result and upper != "M":
            _bad("Путь SVG должен начинаться с M.")
        args, pos = _arguments(data, pos, upper)
        args = _absolute(upper, args, current, command.islower())
        result.append(PathCommand(upper, args))
        current = _endpoint(upper, args, current)
        if upper == "M":
            start = current
            command = "l" if command.islower() else "L"
    return result


def path_arcs(commands):
    """Вернуть дуги как кубики; вход — команды из parse_path."""
    current, start, result = (0.0, 0.0), (0.0, 0.0), []
    for command in commands:
        if command.command == "A":
            result.extend(arc_to_cubics(*current, *command.args))
        if command.command == "M":
            start = command.args
        if command.command == "Z":
            current = start
        elif command.args:
            current = _endpoint(command.command, command.args, current)
    return result


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return parse_path(value) if isinstance(value, (str, bytes)) else value


parse = parse_path
parse_path_data = parse_path
parse_svg_path = parse_path
__all__ = ["PathCommand", "parse_path", "parse", "parse_path_data", "parse_svg_path",
           "path_arcs", "run"]
