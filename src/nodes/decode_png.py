"""Чтение PNG (8 бит) движка Chevron Stitch Renderer.

Типы цвета: 0 (серый), 2 (RGB), 3 (палитра), 4 (серый+альфа), 6 (RGBA);
глубина 8 бит; фильтры строк 0..4 (снятие — png_filters.unfilter); CRC
каждого чанка проверяется; данные IDAT распаковываются zlib.
Чересстрочный PNG и глубина != 8 — отказ data.unsupported.
Прозрачность: альфа типов 4/6 или чанк tRNS (типы 0/2/3).

Приём стенда: run(data) принимает конверт
{"node": "decode_png", "b64": "<PNG в base64>"} и отдаёт ровный JSON
{"node": "decode_png", "width": .., "height": .., "opaque": ..,
"digest": ..}. Чужие данные проходят насквозь (цепочка стенда).
"""
from __future__ import annotations

import base64
import json
import struct
import zlib

from src.errors import EXIT_OK, ChevronError
import src.nodes.png_filters as pf
from src.raster import MAX_PIXELS, MAX_SIDE, Raster

NODE = "decode_png"
SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _chunks(data):
    """Чанки PNG [(тип, тело)] с проверкой CRC; до IEND включительно."""
    data = bytes(data)
    if data[:8] != SIGNATURE:
        raise ChevronError("data.corrupt", "нет подписи PNG")
    pos, out = 8, []
    while True:
        if pos + 12 > len(data):
            raise ChevronError("data.corrupt", "файл обрывается на чанке")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        end = pos + 8 + length
        tag = ctype.decode("latin1")
        if end + 4 > len(data):
            raise ChevronError("data.corrupt", f"чанк {tag} обрезан")
        body = data[pos + 8:end]
        crc = struct.unpack(">I", data[end:end + 4])[0]
        if zlib.crc32(ctype + body) & 0xFFFFFFFF != crc:
            raise ChevronError("data.corrupt", f"CRC чанка {tag} не сошёлся")
        out.append((ctype, body))
        pos = end + 4
        if ctype == b"IEND":
            break
    if out[0][0] != b"IHDR":
        raise ChevronError("data.corrupt", "первый чанк не IHDR")
    return out


def _header(body):
    """IHDR: (width, height, ctype); глубина и режимы проверяются."""
    if len(body) != 13:
        raise ChevronError("data.corrupt", "IHDR неверной длины")
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", body)
    if depth != 8:
        raise ChevronError("data.unsupported", f"глубина {depth} бит (нужно 8)")
    if ctype not in CHANNELS:
        raise ChevronError("data.unsupported", f"тип цвета {ctype}")
    if comp != 0 or filt != 0:
        raise ChevronError("data.unsupported", "сжатие или фильтр не 0")
    if inter != 0:
        raise ChevronError("data.unsupported", "чересстрочный PNG")
    if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE) or w * h > MAX_PIXELS:
        raise ChevronError("data.size", f"размер {w}x{h}")
    return w, h, ctype


def _meta(chunks):
    """Служебные чанки: (палитра|None, tRNS|None)."""
    palette = trns = None
    for ctype, body in chunks:
        if ctype == b"PLTE":
            palette = body
        elif ctype == b"tRNS":
            trns = body
    return palette, trns


def _expand(px, width, height, ctype, palette, trns):
    """Сырые пиксели -> (rgb, alpha|None) по типу цвета."""
    n = width * height
    rgb, alpha = bytearray(), bytearray([255]) * n
    if ctype == 6:
        for i in range(n):
            rgb += px[i * 4:i * 4 + 3]
            alpha[i] = px[i * 4 + 3]
    elif ctype == 4:
        for i in range(n):
            rgb += bytes((px[i * 2],)) * 3
            alpha[i] = px[i * 2 + 1]
    elif ctype in (0, 2):
        step = CHANNELS[ctype]
        key = None
        if trns is not None and len(trns) >= 2 * step:
            key = struct.unpack(f">{step}H", trns[:2 * step])
        for i in range(n):
            p = px[i * step:i * step + step]
            rgb += bytes((p[0],)) * 3 if step == 1 else p
            if key is not None and tuple(p) == key:
                alpha[i] = 0
    else:
        if not palette or len(palette) % 3 or len(palette) > 768:
            raise ChevronError("data.corrupt", "PLTE нет или длина не кратна 3")
        count = len(palette) // 3
        for i in range(n):
            idx = px[i]
            if idx >= count:
                raise ChevronError("data.corrupt", f"индекс {idx} вне {count}")
            rgb += palette[idx * 3:idx * 3 + 3]
            if trns is not None and idx < len(trns):
                alpha[i] = trns[idx]
    return rgb, (None if min(alpha) == 255 else alpha)


def decode_png(data):
    """PNG (байты) -> Raster RGB (+ альфа, если есть прозрачность)."""
    chunks = _chunks(data)
    width, height, ctype = _header(chunks[0][1])
    idat = b"".join(body for ctype_, body in chunks if ctype_ == b"IDAT")
    if not idat:
        raise ChevronError("data.corrupt", "нет чанка IDAT")
    try:
        raw = zlib.decompress(idat)
    except zlib.error as exc:
        raise ChevronError("data.corrupt", f"zlib: {exc}") from exc
    try:
        px = pf.unfilter(raw, width, height, CHANNELS[ctype])
    except ValueError as exc:
        raise ChevronError("data.corrupt", str(exc)) from exc
    palette, trns = _meta(chunks)
    rgb, alpha = _expand(px, width, height, ctype, palette, trns)
    return Raster(width, height, rgb, alpha)


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с PNG в base64 -> сводка JSON; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    try:
        raw = base64.b64decode(str(obj.get("b64", "")), validate=True)
    except ValueError as exc:
        raise ChevronError("data.corrupt", "конверт: base64 не читается") from exc
    raster = decode_png(raw)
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


def _ihdr(ct=0, depth=8, inter=0):
    """Тело IHDR 1x1 для сборки PNG в самопроверке."""
    return struct.pack(">IIBBBBB", 1, 1, depth, ct, 0, 0, inter)


def selftest():
    """Самопроверка: типы 0/2/3/4/6, фильтры 0-4, tRNS, отказы. -> 0 или 20."""
    rows = [bytes((10, 20, 30, 40, 50, 60)), bytes((70, 80, 90, 100, 110, 120))]
    want = [(10, 20, 30, 255), (40, 50, 60, 255),
            (70, 80, 90, 255), (100, 110, 120, 255)]
    filt = [decode_png(pf.make_png(2, 2, 2, pf.filter_rows(rows, 3, ft))).pixel(x, y)
            for ft in range(5) for y in range(2) for x in range(2)]
    gray_raw = pf.make_png(2, 1, 0, pf.filter_rows([bytes((5, 9))], 1, 0))
    gray = decode_png(gray_raw)
    pal = decode_png(pf.make_png(2, 1, 3, pf.filter_rows([bytes((0, 1))], 1, 0),
                                 palette=(1, 2, 3, 4, 5, 6), trns=(0, 255)))
    ga = decode_png(pf.make_png(1, 1, 4, pf.filter_rows([bytes((7, 128))], 2, 0)))
    rgba = decode_png(pf.make_png(1, 1, 6, pf.filter_rows([bytes((1, 2, 3, 0))], 4, 0)))
    tr2 = decode_png(pf.make_png(2, 1, 2, pf.filter_rows([bytes((1, 2, 3, 9, 9, 9))], 3, 0),
                                 trns=(0, 1, 0, 2, 0, 3)))
    good = pf.make_png(1, 1, 0, pf.filter_rows([bytes((1,))], 1, 0))
    bad_crc = bytearray(good)
    bad_crc[good.index(b"IDAT") + 5] ^= 0xFF
    env = json.dumps({"node": NODE, "b64": base64.b64encode(good).decode("ascii")})
    summary = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    zbad = (pf.SIGNATURE + pf.chunk(b"IHDR", _ihdr()) + pf.chunk(b"IDAT", b"abcd")
            + pf.chunk(b"IEND", b""))
    noidat = pf.SIGNATURE + pf.chunk(b"IHDR", _ihdr()) + pf.chunk(b"IEND", b"")
    checks = [
        filt == want * 5,
        gray.pixel(0, 0) == (5, 5, 5, 255) and gray.pixel(1, 0) == (9, 9, 9, 255)
        and gray.alpha is None,
        pal.pixel(0, 0) == (1, 2, 3, 0) and pal.pixel(1, 0) == (4, 5, 6, 255),
        ga.pixel(0, 0) == (7, 7, 7, 128) and not ga.is_opaque(),
        rgba.pixel(0, 0) == (1, 2, 3, 0),
        tr2.pixel(0, 0) == (1, 2, 3, 0) and tr2.pixel(1, 0) == (9, 9, 9, 255),
        summary == {"node": NODE, "width": 1, "height": 1, "opaque": True,
                    "digest": decode_png(good).digest()},
        run(b"\x00\x01") == b"\x00\x01",
        run(b'{"node": "decode_bmp"}') == b'{"node": "decode_bmp"}',
        _raises("data.corrupt", "подпис", lambda: decode_png(b"PNG?")),
        _raises("data.corrupt", "CRC", lambda: decode_png(bytes(bad_crc))),
        _raises("data.corrupt", "обрезан", lambda: decode_png(good[:-13])),
        _raises("data.unsupported", "чересстрочн",
                lambda: decode_png(pf.make_png(1, 1, 0, b"\x00\x01", inter=1))),
        _raises("data.unsupported", "глубина 16",
                lambda: decode_png(pf.make_png(1, 1, 0, b"\x00\x01", depth=16))),
        _raises("data.unsupported", "тип цвета 5",
                lambda: decode_png(pf.make_png(1, 1, 5, b"\x00\x01"))),
        _raises("data.corrupt", "индекс",
                lambda: decode_png(pf.make_png(1, 1, 3, b"\x00\x01",
                                               palette=(1, 2, 3)))),
        _raises("data.corrupt", "zlib", lambda: decode_png(zbad)),
        _raises("data.corrupt", "фильтр",
                lambda: decode_png(pf.make_png(1, 1, 0, b"\x07\x01"))),
        _raises("data.corrupt", "IDAT", lambda: decode_png(noidat)),
        _raises("data.corrupt", "base64",
                lambda: run(b'{"node": "decode_png", "b64": "@@"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка decode_png: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
