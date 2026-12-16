"""Чтение BMP движка Chevron Stitch Renderer.

Поддерживаются: 24 и 32 бита без сжатия (BI_RGB) и 8 бит с палитрой,
заголовок BITMAPINFOHEADER (40 байт) и старше. Сжатие, 16 бит, 1/4 бита
и заголовок 12 байт — отказ data.unsupported. Высота со знаком минус —
картинка сверху вниз; обычная — снизу вверх. В 32-битном BI_RGB четвёртый
байт пикселя по стандарту не определён и игнорируется (картинка непрозрачная).
Строки выровнены до 4 байт; хвосты выравнивания пропускаются.

Приём стенда: run(data) принимает конверт {"node": "decode_bmp", "b64": ...}
и отдаёт ровный JSON-сводку; чужие данные проходят насквозь.
"""
from __future__ import annotations

import base64
import json
import struct

from src.errors import EXIT_OK, ChevronError
from src.raster import MAX_PIXELS, MAX_SIDE, Raster

NODE = "decode_bmp"
SIGNATURE = b"BM"
DIB_MIN = 40
BPPS = (8, 24, 32)


def _dims(width, height):
    """Размеры BMP: (ширина, высота, сверху_вниз) с проверкой лимитов."""
    if width < 1 or height == 0:
        raise ChevronError("data.corrupt", f"размер {width}x{height}")
    topdown = height < 0
    height = abs(height)
    if width > MAX_SIDE or height > MAX_SIDE or width * height > MAX_PIXELS:
        raise ChevronError("data.size", f"размер {width}x{height}")
    return width, height, topdown


def _headers(data):
    """Разобрать файловый и DIB-заголовки -> словарь полей."""
    if len(data) < 26:
        raise ChevronError("data.corrupt", "файл короче заголовка BMP")
    if data[:2] != SIGNATURE:
        raise ChevronError("data.corrupt", "нет подписи BMP")
    offset = struct.unpack("<I", data[10:14])[0]
    dib = struct.unpack("<I", data[14:18])[0]
    if dib < DIB_MIN:
        raise ChevronError("data.unsupported", f"заголовок BMP {dib} байт (нужен 40+)")
    if 14 + dib > len(data):
        raise ChevronError("data.corrupt", "DIB-заголовок обрезан")
    width, height, planes, bpp, comp = struct.unpack("<iiHHI", data[18:34])
    used = struct.unpack("<I", data[46:50])[0] if dib >= 40 else 0
    if planes != 1:
        raise ChevronError("data.corrupt", f"planes={planes} (нужно 1)")
    if bpp not in BPPS:
        raise ChevronError("data.unsupported", f"глубина {bpp} бит")
    if comp != 0:
        raise ChevronError("data.unsupported", f"сжатие BMP {comp}")
    width, height, topdown = _dims(width, height)
    return {"width": width, "height": height, "topdown": topdown, "bpp": bpp,
            "used": used, "dib": dib, "offset": offset}


def _palette(data, info):
    """Палитра 8-битного BMP -> байты RGB (или None для 24/32 бит)."""
    if info["bpp"] != 8:
        return None
    start = 14 + info["dib"]
    count = info["used"] or 256
    if count > 256 or start + count * 4 > len(data):
        raise ChevronError("data.corrupt", "палитра BMP обрезана")
    if info["offset"] < start + count * 4:
        raise ChevronError("data.corrupt", "смещение данных внутри палитры")
    pal = bytearray()
    for i in range(count):
        b, g, r = data[start + i * 4:start + i * 4 + 3]
        pal += bytes((r, g, b))
    return bytes(pal)


def _row_size(width, bpp):
    """Длина строки BMP с выравниванием до 4 байт."""
    return ((width * bpp + 31) // 32) * 4


def _decode_rows(data, info, palette, row_bytes):
    """Пиксели в порядке строк сверху вниз -> байты RGB."""
    width, height, bpp = info["width"], info["height"], info["bpp"]
    base, out = info["offset"], bytearray()
    step = bpp // 8
    for y in range(height):
        sy = y if info["topdown"] else height - 1 - y
        pos = base + sy * row_bytes
        line = data[pos:pos + row_bytes]
        if bpp == 24:
            for x in range(width):
                b, g, r = line[x * 3:x * 3 + 3]
                out += bytes((r, g, b))
        elif bpp == 32:
            for x in range(width):
                b, g, r = line[x * 4:x * 4 + 3]
                out += bytes((r, g, b))
        else:
            for x in range(width):
                idx = line[x]
                if idx * 3 + 3 > len(palette):
                    raise ChevronError("data.corrupt", f"индекс палитры {idx}")
                out += palette[idx * 3:idx * 3 + 3]
    return out


def decode_bmp(data):
    """BMP (байты) -> Raster RGB (непрозрачный)."""
    data = bytes(data)
    info = _headers(data)
    palette = _palette(data, info)
    row_bytes = _row_size(info["width"], info["bpp"])
    need = info["offset"] + row_bytes * info["height"]
    if need > len(data):
        raise ChevronError("data.corrupt", f"данные обрезаны: нужно {need}")
    rgb = _decode_rows(data, info, palette, row_bytes)
    return Raster(info["width"], info["height"], rgb, None)


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с BMP в base64 -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    try:
        raw = base64.b64decode(str(obj.get("b64", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "конверт: base64 не читается") from exc
    raster = decode_bmp(raw)
    summary = {"node": NODE, "width": raster.width, "height": raster.height,
               "opaque": raster.is_opaque(), "digest": raster.digest()}
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _make_bmp(width, height, bpp, rows, palette=None, topdown=False,
              comp=0, planes=1):
    """Собрать BMP для самопроверки; rows — строки пикселей без выравнивания."""
    palette = palette or b""
    row_bytes = _row_size(width, bpp)
    body = b"".join(row + b"\x00" * (row_bytes - len(row)) for row in rows)
    used = len(palette) // 4 if palette else 0
    dib = struct.pack("<IiiHHIIiiII", 40, width, -height if topdown else height,
                      planes, bpp, comp, len(body), 0, 0, used, 0)
    offset = 14 + 40 + len(palette)
    header = b"BM" + struct.pack("<IHHI", offset + len(body), 0, 0, offset)
    return header + dib + palette + body


def _raises(kind, word, fn):
    """Вызов обязан дать ChevronError вида kind и с word в тексте."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind and word in str(exc)
    return False


def selftest():
    """Самопроверка: 24/32/8 бит, палитра, сверху вниз, отказы. -> 0 или 20."""
    b24 = _make_bmp(2, 1, 24, [bytes((30, 20, 10, 60, 50, 40))])
    b32 = _make_bmp(1, 1, 32, [bytes((3, 2, 1, 0))])
    pal = bytes((3, 2, 1, 0, 6, 5, 4, 0))
    b8 = _make_bmp(2, 1, 8, [bytes((1, 0))], palette=pal)
    top = _make_bmp(2, 2, 24, [bytes((1, 0, 0) * 2), bytes((2, 0, 0) * 2)],
                    topdown=True)
    env = json.dumps({"node": NODE, "b64": base64.b64encode(b24).decode("ascii")})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    r24, r32, r8, rtop = decode_bmp(b24), decode_bmp(b32), decode_bmp(b8), decode_bmp(top)
    checks = [
        r24.pixel(0, 0) == (10, 20, 30, 255) and r24.pixel(1, 0) == (40, 50, 60, 255),
        r32.pixel(0, 0) == (1, 2, 3, 255) and r32.is_opaque(),
        r8.pixel(0, 0) == (4, 5, 6, 255) and r8.pixel(1, 0) == (1, 2, 3, 255),
        rtop.pixel(0, 0) == (0, 0, 1, 255) and rtop.pixel(0, 1) == (0, 0, 2, 255),
        summary == {"node": NODE, "width": 2, "height": 1, "opaque": True,
                    "digest": r24.digest()},
        run(b"\x01\x02") == b"\x01\x02",
        run(b'{"node": "decode_ppm"}') == b'{"node": "decode_ppm"}',
        _raises("data.corrupt", "подписи", lambda: decode_bmp(b"XX" + b24[2:])),
        _raises("data.corrupt", "короче", lambda: decode_bmp(b"BM")),
        _raises("data.corrupt", "обрезан", lambda: decode_bmp(b24[:-2])),
        _raises("data.corrupt", "короче", lambda: decode_bmp(b24[:20])),
        _raises("data.unsupported", "сжатие",
                lambda: decode_bmp(_make_bmp(1, 1, 24, [b"\x00\x00\x00"], comp=1))),
        _raises("data.unsupported", "глубина",
                lambda: decode_bmp(_make_bmp(1, 1, 16, [b"\x00\x00"]))),
        _raises("data.corrupt", "planes",
                lambda: decode_bmp(_make_bmp(1, 1, 24, [b"\x00\x00\x00"], planes=2))),
        _raises("data.corrupt", "палитра",
                lambda: decode_bmp(_make_bmp(1, 1, 8, [b"\x00"], palette=None))),
        _raises("data.corrupt", "индекс",
                lambda: decode_bmp(_make_bmp(1, 1, 8, [b"\x05"], palette=pal))),
        _raises("data.unsupported", "заголовок",
                lambda: decode_bmp(b24[:14] + struct.pack("<I", 12) + b24[18:])),
        _raises("data.corrupt", "base64",
                lambda: run(b'{"node": "decode_bmp", "b64": "@@"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка decode_bmp: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
