"""Разбор SVG: сцена, формы, стили и накопленные преобразования."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from src.errors import ChevronError
from src.nodes.svg_path import parse_path
from src.nodes.svg_xform import IDENTITY, multiply, parse_transform

_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_STYLE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
_INHERITED = {"fill", "stroke", "stroke-width", "fill-rule", "clip-rule", "color",
              "fill-opacity", "stroke-opacity", "stroke-linecap", "stroke-linejoin",
              "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "visibility"}
_DEFAULT = {"fill": "black", "stroke": "none", "stroke-width": "1", "fill-rule": "nonzero",
            "opacity": "1", "fill-opacity": "1", "stroke-opacity": "1",
            "stroke-linecap": "butt", "stroke-linejoin": "miter", "visibility": "visible",
            "display": "inline"}
_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


@dataclass
class Shape:
    tag: str
    data: object
    style: dict
    transform: tuple
    id: str | None = None
    class_name: str = ""

    @property
    def kind(self): return self.tag


@dataclass
class Scene:
    width: float
    height: float
    viewbox: tuple | None
    shapes: list = field(default_factory=list)

    @property
    def elements(self): return self.shapes
    @property
    def size(self): return self.width, self.height


def _bad(detail):
    raise ChevronError("invalid_image", detail=detail)


def _tag(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _data(value):
    if isinstance(value, (str, bytes, bytearray)):
        return value
    if isinstance(value, Path):
        try:
            return value.read_bytes()
        except OSError as exc:
            raise ChevronError("input_read", detail=str(exc)) from exc
    if hasattr(value, "read"):
        return _data(value.read())
    _bad("Нужны XML-байты, текст или путь SVG.")


def _numbers(text):
    return [float(value) for value in _NUMBER.findall(text or "")]


def _number(value, default=0.0):
    if value is None:
        return default
    values = _numbers(value)
    if len(values) != 1:
        _bad(f"Неверное число SVG: {value}.")
    return values[0]


def _length(value, default):
    if value is None:
        return default
    if value.strip().endswith("%"):
        return default
    return _number(value, default)


def _declarations(text):
    result = {}
    for part in (text or "").split(";"):
        key, sep, value = part.partition(":")
        if sep and key.strip():
            result[key.strip().lower()] = value.strip().split("!", 1)[0].strip()
    return result


def _rules(root):
    rules = []
    for element in root.iter():
        if _tag(element.tag) == "style" and element.text:
            for match in _STYLE.finditer(element.text):
                for selector in match.group(1).split(","):
                    rules.append((selector.strip(), _declarations(match.group(2))))
    def priority(item):
        selector = item[0]
        return 100 if selector.startswith("#") else 10 if selector.startswith(".") else 1
    return sorted(rules, key=priority)


def _matches(selector, element):
    tag = _tag(element.tag)
    if selector == "*" or selector == tag:
        return True
    if selector.startswith("#"):
        return selector[1:] == element.get("id", "")
    if selector.startswith("."):
        return selector[1:] in element.get("class", "").split()
    return False


def _style(element, parent, rules):
    style = {key: value for key, value in parent.items() if key in _INHERITED}
    style.update({key: value for key, value in _DEFAULT.items() if key not in style})
    own_opacity = None
    for key in set(_INHERITED) | {"opacity", "display"}:
        if key in element.attrib:
            style[key] = element.attrib[key]
            if key == "opacity":
                own_opacity = element.attrib[key]
    for selector, declarations in rules:
        if _matches(selector, element):
            style.update(declarations)
            if "opacity" in declarations:
                own_opacity = declarations["opacity"]
    inline = _declarations(element.get("style"))
    style.update(inline)
    if "opacity" in inline:
        own_opacity = inline["opacity"]
    style["opacity"] = (str(float(parent.get("opacity", "1")) * float(own_opacity))
                        if own_opacity is not None else parent.get("opacity", "1"))
    return style


def _shape(tag, element):
    attr = element.attrib
    if tag == "path":
        return parse_path(attr.get("d", ""))
    if tag == "rect":
        rx = _number(attr.get("rx"), _number(attr.get("ry")))
        ry = _number(attr.get("ry"), rx)
        return {"x": _number(attr.get("x")), "y": _number(attr.get("y")),
                "width": _number(attr.get("width")), "height": _number(attr.get("height")),
                "rx": rx, "ry": ry}
    if tag == "circle":
        return {key: _number(attr.get(key)) for key in ("cx", "cy", "r")}
    if tag == "ellipse":
        return {key: _number(attr.get(key)) for key in ("cx", "cy", "rx", "ry")}
    if tag == "line":
        return {key: _number(attr.get(key)) for key in ("x1", "y1", "x2", "y2")}
    values = _numbers(attr.get("points"))
    if len(values) % 2:
        _bad("Нечётное число координат SVG.")
    return list(zip(values[::2], values[1::2]))


def _walk(element, parent_style, parent_matrix, rules, shapes):
    tag = _tag(element.tag)
    if tag in ("defs", "style", "title", "desc"):
        return
    style = _style(element, parent_style, rules)
    if style.get("display") == "none":
        return
    matrix = multiply(parent_matrix, parse_transform(element.get("transform")))
    if tag in _SHAPES:
        shapes.append(Shape(tag, _shape(tag, element), style, matrix,
                            element.get("id"), element.get("class", "")))
    for child in element:
        _walk(child, style, matrix, rules, shapes)


def parse_svg(value):
    """Разобрать SVG в Scene с формами, стилями и матрицами."""
    try:
        root = ET.fromstring(_data(value))
    except ET.ParseError as exc:
        _bad(f"Неверный XML SVG: {exc}")
    if _tag(root.tag) != "svg":
        _bad("Корень SVG должен быть svg.")
    values = _numbers(root.get("viewBox"))
    if values and len(values) != 4:
        _bad("viewBox должен содержать 4 числа.")
    viewbox = tuple(values) if values else None
    if viewbox and (viewbox[2] <= 0 or viewbox[3] <= 0):
        _bad("Размер viewBox должен быть положительным.")
    default_w = viewbox[2] if viewbox else 300.0
    default_h = viewbox[3] if viewbox else 150.0
    width = _length(root.get("width"), default_w)
    height = _length(root.get("height"), default_h)
    if width <= 0 or height <= 0:
        _bad("Размер SVG должен быть положительным.")
    shapes = []
    _walk(root, _DEFAULT, IDENTITY, _rules(root), shapes)
    return Scene(width, height, viewbox, shapes)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return value if isinstance(value, Scene) else parse_svg(value)


parse_scene = parse_svg
parse_svg_scene = parse_svg
__all__ = ["Shape", "Scene", "parse_svg", "parse_scene", "parse_svg_scene", "run"]
