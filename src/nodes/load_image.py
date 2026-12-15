"""Загрузка изображения движка Chevron Stitch Renderer: формат по первым байтам.

Порядок распознавания (детерминированный):
  * PNG  — подпись 89 50 4E 47 0D 0A 1A 0A;
  * BMP  — подпись «BM»;
  * PPM  — магический номер «P6» или «P3» (после них пробел или перевод строки);
  * SVG  — текст XML с корнем <svg (BOM, пробелы и XML-декларация допускаются).
Пустой файл — отказ data.empty; чужой формат — input.format.
SVG на этом шаге распознаётся и возвращается как помеченный текст, если
передан флаг allow_svg=True (для растрового шага svg_scene -> svg_raster);
по умолчанию SVG в растровую загрузку не принимается (data.unsupported).

Приём стенда: run(data) принимает конверт {"node": "load_image", "b64": ...}
и отдаёт сводку JSON {"node": .., "format": .., "width": .., "height": ..,
"digest": ..}; чужие данные проходят насквозь.
"""
from __future__ import annotations

import base64
import json
import re

from src.errors import EXIT_OK, ChevronError
from src.nodes.decode_bmp import decode_bmp
from src.nodes.decode_ppm import decode_ppm
from src.nodes.decode_png import decode_png

NODE = "load_image"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
SVG_ROOT = re.compile(r"<svg[\s>]", re.IGNORECASE)
MAX_IMAGE_BYTES = 64 * 1024 * 1024


def sniff(data):
    """Формат по первым байтам: 'png' | 'bmp' | 'ppm' | 'svg'. -> строка."""
    data = bytes(data)
    if not data:
        raise ChevronError("data.empty", "файл пуст")
    if data[:8] == PNG_SIG:
        return "png"
    if data[:2] == b"BM":
        return "bmp"
    head = data[:3]
    if head[:2] in (b"P6", b"P3") and (len(head) == 2 or head[2:3] in b" \t\n\r\v\f"):
        return "ppm"
    if head == b"\xef\xbb\xbf":
        return "svg" if _is_svg(data[3:]) else _bad()
    if head[:1] == b"<" or data.lstrip()[:1] == b"<":
        return "svg" if _is_svg(data) else _bad()
    return _bad()


def _bad():
    """Чужой формат: исключение input.format."""
    raise ChevronError("input.format", "не PNG, не BMP, не PPM и не SVG")


def _is_svg(data):
    """Похож ли текст на SVG: UTF-8 и корень <svg (допустимы декларация и DOCTYPE)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not text.isprintable() and "\n" not in text[:4096]:
        return False
    return SVG_ROOT.search(text[:65536]) is not None


def load_image(data, allow_svg=False):
    """Байты изображения -> (формат, Raster | текст SVG | None, примечание)."""
    data = bytes(data)
    if len(data) > MAX_IMAGE_BYTES:
        raise ChevronError("data.size", f"файл {len(data)} байт > {MAX_IMAGE_BYTES}")
    fmt = sniff(data)
    if fmt == "png":
        return fmt, decode_png(data)
    if fmt == "bmp":
        return fmt, decode_bmp(data)
    if fmt == "ppm":
        return fmt, decode_ppm(data)
    if not allow_svg:
        raise ChevronError("data.unsupported", "SVG грузится через svg_scene")
    return fmt, data.decode("utf-8")


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с файлом в base64 -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    try:
        raw = base64.b64decode(str(obj.get("b64", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "конверт: base64 не читается") from exc
    fmt, raster = load_image(raw, allow_svg=False)
    summary = {"node": NODE, "format": fmt, "width": raster.width,
               "height": raster.height, "digest": raster.digest()}
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: PNG/BMP/PPM/SVG по первым байтам, отказы. -> 0 или 20."""
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 13
           + b"\x00" * 4)
    ppm = b"P6\n1 1\n255\n\x01\x02\x03"
    bmp = (b"BM" + b"\x00" * 12 + b"\x28\x00\x00\x00" + b"\x01\x00\x00\x00"
           + b"\x01\x00\x00\x00" + b"\x01\x00" + b"\x18\x00" + b"\x00" * 24)
    svg = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"/>'
    env = json.dumps({"node": NODE, "b64": base64.b64encode(ppm).decode("ascii")})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    checks = [
        sniff(png) == "png" and sniff(bmp) == "bmp" and sniff(ppm) == "ppm",
        sniff(svg) == "svg" and sniff(b"\xef\xbb\xbf" + svg) == "svg",
        _raises("input.format", lambda: sniff(b"<html>")),
        load_image(ppm)[0] == "ppm" and load_image(ppm)[1].pixel(0, 0) == (1, 2, 3, 255),
        load_image(ppm, allow_svg=True)[0] == "ppm"
        and load_image(ppm, allow_svg=True)[1].digest() == load_image(ppm)[1].digest(),
        load_image(svg, allow_svg=True) == ("svg", svg.decode("utf-8")),
        _raises("data.unsupported", lambda: load_image(svg)),
        _raises("data.empty", lambda: sniff(b"")),
        _raises("input.format", lambda: sniff(b"GIF89a")),
        _raises("data.corrupt", lambda: load_image(png)),
        summary == {"node": NODE, "format": "ppm", "width": 1, "height": 1,
                    "digest": load_image(ppm)[1].digest()},
        run(b"\x00\x01") == b"\x00\x01",
        run(b'{"node": "decode_png"}') == b'{"node": "decode_png"}',
        _raises("data.corrupt",
                lambda: run(b'{"node": "load_image", "b64": "@@"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка load_image: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
