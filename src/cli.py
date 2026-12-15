"""Запуск Chevron Stitch Renderer без окна."""

import argparse
import base64
import binascii
import json
import sys
from collections.abc import Mapping
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.engine import render
from src.errors import ChevronError


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ChevronError("invalid_request", detail=message)


def _json(value):
    if value == "-":
        text = sys.stdin.read()
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        text = value
    else:
        try: text = Path(value).read_text(encoding="utf-8")
        except OSError as exc:
            code = "input_not_found" if isinstance(exc, FileNotFoundError) else "input_read"
            raise ChevronError(code, detail=str(exc)) from exc
    try: return json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ChevronError("invalid_json", detail="Неверный JSON запроса.") from exc


def _integer(value):
    try: return int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("должно быть целым числом") from exc


def _parser():
    parser = _Parser(prog="chevron", description="Chevron Stitch Renderer — запуск без окна")
    parser.add_argument("input", nargs="?", help="входной SVG, PNG, BMP или PPM")
    parser.add_argument("-r", "--request", help="JSON-запрос или - для стандартного ввода")
    parser.add_argument("-i", "--input", dest="input_option", help="входной файл")
    parser.add_argument("-o", "--output", "--output-dir", dest="output", help="папка результата")
    parser.add_argument("-W", "--width", type=_integer)
    parser.add_argument("-H", "--height", type=_integer)
    parser.add_argument("--fit", help="contain, cover или stretch")
    parser.add_argument("-c", "--colors", type=_integer, help="число ниток от 1 до 16")
    parser.add_argument("--background", help="HEX или имя фона")
    parser.add_argument("--fill", help="имя узора")
    parser.add_argument("--angle", type=float)
    parser.add_argument("--step", type=float)
    parser.add_argument("--length", type=float)
    parser.add_argument("--slope", type=float)
    parser.add_argument("--seed", type=_integer)
    parser.add_argument("--style", help="JSON-объект стиля")
    parser.add_argument("--overrides", help="JSON-объект ручных замен")
    parser.add_argument("--override", action="append", default=[], help="индекс=нить; повторяется")
    parser.add_argument("--quiet", action="store_true", help="не печатать сообщение об успехе")
    parser.add_argument("--version", action="version", version="Chevron Stitch Renderer 1")
    return parser


def _overrides(args):
    result = {}
    if args.overrides:
        value = _json(args.overrides)
        if not isinstance(value, Mapping):
            raise ChevronError("invalid_params", detail="Замены должны быть объектом.")
        result.update(value)
    for item in args.override:
        if "=" not in item:
            raise ChevronError("invalid_params", detail="Замена должна иметь вид индекс=нить.")
        key, value = item.split("=", 1)
        if key in result:
            raise ChevronError("invalid_color", detail="В ручных заменах повторяется цвет.")
        result[key] = value
    return result or None


def _inline(value):
    if not isinstance(value, Mapping):
        return value
    kind = value.get("kind", value.get("encoding"))
    data = value.get("data")
    if kind == "base64" and isinstance(data, str):
        try:
            return base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ChevronError("invalid_request", detail="Неверные данные base64.") from exc
    if kind in ("text", "svg") and isinstance(data, str):
        return data.encode("utf-8")
    return value


def _request(args):
    request = _json(args.request) if args.request else {"version": 1}
    if not isinstance(request, Mapping):
        raise ChevronError("invalid_request", detail="Запрос должен быть объектом.")
    request = dict(request)
    if "input" in request:
        request["input"] = _inline(request["input"])
    input_value = args.input_option or args.input
    if input_value: request["input"] = input_value
    if args.output: request["output"] = args.output
    for key in ("width", "height", "fit", "colors", "background", "fill", "angle", "step",
                "length", "slope", "seed"):
        value = getattr(args, key)
        if value is not None: request[key] = value
    if args.style:
        style = _json(args.style)
        if not isinstance(style, Mapping):
            raise ChevronError("invalid_style", detail="Стиль должен быть объектом.")
        stitch = dict(request.get("stitch", {}))
        stitch["style"] = dict(stitch.get("style", {}), **style)
        request["stitch"] = stitch
    overrides = _overrides(args)
    if overrides is not None: request["overrides"] = overrides
    return request


def main(argv=None):
    try:
        if argv is None and len(sys.argv) == 1 and not sys.stdin.isatty():
            raw = sys.stdin.read()
            if raw.lstrip().startswith(("{", "[")):
                argv = ["--request", raw]
        args = _parser().parse_args(argv)
        request = _request(args)
        if not args.request and not request.get("input"):
            raise ChevronError("invalid_request", detail="Нужен входной файл или JSON-запрос.")
        render(request)
        if not args.quiet:
            print("Готово: before.png, after.png, result.json")
        return 0
    except ChevronError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except Exception:
        print("Внутренняя ошибка.", file=sys.stderr)
        return 4


def run(value=None):
    return main(value)


if __name__ == "__main__":
    raise SystemExit(main())
