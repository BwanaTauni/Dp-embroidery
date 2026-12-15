"""Чтение PPM (P6 — двоичный, P3 — текстовый) движка Chevron Stitch Renderer.

Заголовок: магический номер, ширина, высота, максимум яркости (1..255);
между токенами — пробелы и переводы строк; строка с «#» до конца строки —
комментарий. Яркость > 255 — отказ data.unsupported; 0 — data.corrupt.
В P6 после максимума яркости идёт ровно один разделительный пробельный байт,
затем width*height*3 байт; лишние байты — отказ. В P3 значения читаются
как числа до закрытия кадра; лишние числа — отказ. Если максимум яркости
не 255, значения масштабируются к 255 с округлением к ближайшему.

Приём стенда: run(data) принимает конверт {"node": "decode_ppm", "b64": ...}
и отдаёт ровный JSON-сводку; чужие данные проходят насквозь.
"""
from __future__ import annotations

import base64
import json

from src.errors import EXIT_OK, ChevronError
from src.raster import MAX_PIXELS, MAX_SIDE, Raster

NODE = "decode_ppm"
MAGICS = (b"P6", b"P3")
SPACE = b" \t\n\r\v\f"


def _token(data, pos):
    """Следующий токен заголовка (пропуск пробелов и #-комментариев)."""
    n = len(data)
    while pos < n:
        c = data[pos:pos + 1]
        if c == b"#":
            while pos < n and data[pos:pos + 1] not in (b"\n", b"\r"):
                pos += 1
        elif c in SPACE:
            pos += 1
        else:
            break
    start = pos
    while pos < n and data[pos:pos + 1] not in SPACE and data[pos:pos + 1] != b"#":
        pos += 1
    return data[start:pos], pos


def _int_token(raw, name):
    """Токен заголовка как положительное целое; иначе data.corrupt."""
    if not raw or not raw.isdigit():
        raise ChevronError("data.corrupt", f"{name}: не число {raw[:12]!r}")
    return int(raw)


def _header(data):
    """Разбор заголовка -> (магия, ширина, высота, максимум, позиция)."""
    pos, toks = 0, []
    for _ in range(4):
        raw, pos = _token(data, pos)
        if not raw:
            raise ChevronError("data.corrupt", "заголовок PPM обрывается")
        toks.append(raw)
    magic = toks[0]
    if magic not in MAGICS:
        raise ChevronError("data.unsupported", f"магия {magic[:8]!r} (нужно P6/P3)")
    width = _int_token(toks[1], "ширина")
    height = _int_token(toks[2], "высота")
    maxval = _int_token(toks[3], "яркость")
    if maxval == 0:
        raise ChevronError("data.corrupt", "максимум яркости 0")
    if maxval > 255:
        raise ChevronError("data.unsupported", f"яркость {maxval} (нужно <= 255)")
    if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE) \
            or width * height > MAX_PIXELS:
        raise ChevronError("data.size", f"размер {width}x{height}")
    return magic, width, height, maxval, pos


def _scale(value, maxval):
    """Яркость 0..maxval -> байт 0..255 с округлением к ближайшему."""
    if not 0 <= value <= maxval:
        raise ChevronError("data.corrupt", f"яркость {value} вне 0..{maxval}")
    if maxval == 255:
        return value
    return (value * 255 + maxval // 2) // maxval


def _binary_pixels(data, pos, count, maxval):
    """P6: ровно count*3 байт после одного разделительного пробела."""
    if pos >= len(data) or data[pos:pos + 1] not in SPACE:
        raise ChevronError("data.corrupt", "после яркости нет пробела")
    body = data[pos + 1:]
    need = count * 3
    if len(body) < need:
        raise ChevronError("data.corrupt", f"данные обрезаны: {len(body)} < {need}")
    if len(body) > need:
        raise ChevronError("data.corrupt", f"лишние байты: {len(body)} > {need}")
    if maxval == 255:
        return bytes(body)
    return bytes(_scale(b, maxval) for b in body)


def _text_pixels(data, pos, count, maxval):
    """P3: ровно count*3 чисел 0..maxval через пробелы; лишнее — отказ."""
    out = bytearray()
    for _ in range(count * 3):
        raw, pos = _token(data, pos)
        if not raw:
            raise ChevronError("data.corrupt", "числа кадра обрываются")
        value = _int_token(raw, "пиксель")
        out.append(_scale(value, maxval))
    tail, _ = _token(data, pos)
    if tail:
        raise ChevronError("data.corrupt", f"лишние данные после кадра: {tail[:12]!r}")
    return bytes(out)


def decode_ppm(data):
    """PPM (P6/P3, байты) -> Raster RGB (непрозрачный)."""
    data = bytes(data)
    magic, width, height, maxval, pos = _header(data)
    count = width * height
    if magic == b"P6":
        rgb = _binary_pixels(data, pos, count, maxval)
    else:
        rgb = _text_pixels(data, pos, count, maxval)
    return Raster(width, height, rgb, None)


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с PPM в base64 -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    try:
        raw = base64.b64decode(str(obj.get("b64", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "конверт: base64 не читается") from exc
    raster = decode_ppm(raw)
    summary = {"node": NODE, "width": raster.width, "height": raster.height,
               "opaque": raster.is_opaque(), "digest": raster.digest()}
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _raises(kind, word, fn):
    """Вызов обязан дать ChevronError вида kind и с word в тексте."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind and word in str(exc)
    return False


def selftest():
    """Самопроверка: P6, P3, комментарии, масштаб яркости, отказы. -> 0 или 20."""
    p6 = b"P6\n2 1\n255\n" + bytes((1, 2, 3, 4, 5, 6))
    p3 = b"P3\n# note\n2 1\n255\n1 2 3\n4 5 6\n"
    p6_15 = b"P6 1 1 15 " + bytes((15, 0, 8))
    p3_15 = b"P3\n1 1\n15\n15 0 8\n"
    r6, r3 = decode_ppm(p6), decode_ppm(p3)
    env = json.dumps({"node": NODE, "b64": base64.b64encode(p6).decode("ascii")})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    checks = [
        r6.pixel(0, 0) == (1, 2, 3, 255) and r6.pixel(1, 0) == (4, 5, 6, 255),
        r3.pixel(0, 0) == (1, 2, 3, 255) and r3.pixel(1, 0) == (4, 5, 6, 255),
        r6.is_opaque() and r6.digest() == r3.digest(),
        decode_ppm(p6_15).pixel(0, 0) == (255, 0, 136, 255),
        decode_ppm(p3_15).pixel(0, 0) == (255, 0, 136, 255),
        decode_ppm(b"P3\n1 1\n255\n7 8 9").pixel(0, 0) == (7, 8, 9, 255),
        summary == {"node": NODE, "width": 2, "height": 1, "opaque": True,
                    "digest": r6.digest()},
        run(b"\x01\x02") == b"\x01\x02",
        run(b'{"node": "decode_bmp"}') == b'{"node": "decode_bmp"}',
        _raises("data.unsupported", "магия", lambda: decode_ppm(b"P5\n1 1\n255\n\x00")),
        _raises("data.corrupt", "обрывается", lambda: decode_ppm(b"P6\n2 1")),
        _raises("data.corrupt", "не число", lambda: decode_ppm(b"P6\nx 1\n255\n")),
        _raises("data.unsupported", "яркость 256",
                lambda: decode_ppm(b"P6\n1 1\n256\n\x00\x00\x00")),
        _raises("data.corrupt", "яркости 0", lambda: decode_ppm(b"P6\n1 1\n0\n")),
        _raises("data.corrupt", "пробела", lambda: decode_ppm(b"P6\n1 1\n255")),
        _raises("data.corrupt", "обрезаны", lambda: decode_ppm(b"P6\n1 1\n255\n\x01\x02")),
        _raises("data.corrupt", "лишние байты",
                lambda: decode_ppm(b"P6\n1 1\n255\n\x01\x02\x03\x04")),
        _raises("data.corrupt", "кадр", lambda: decode_ppm(b"P3\n1 1\n255\n1 2")),
        _raises("data.corrupt", "вне 0..255",
                lambda: decode_ppm(b"P3\n1 1\n255\n1 2 300")),
        _raises("data.corrupt", "лишние данные",
                lambda: decode_ppm(b"P3\n1 1\n255\n1 2 3 4")),
        _raises("data.size", "размер", lambda: decode_ppm(b"P6\n0 1\n255\n")),
        _raises("data.corrupt", "base64",
                lambda: run(b'{"node": "decode_ppm", "b64": "@@"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка decode_ppm: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
