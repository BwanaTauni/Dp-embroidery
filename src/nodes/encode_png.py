"""Запись PNG (RGB8, без альфа-канала) движка Chevron Stitch Renderer.

Выход детерминирован: один и тот же растр даёт байт-в-байт одинаковый PNG
(фильтр строк 0 None, один чанк IDAT, zlib уровень 6, без меток времени).
Растр с прозрачностью сначала накладывается на белый фон (Raster.flatten).
Проверка перед записью: пиксели читаются в поток IDAT строчно; длина
буфера обязана быть width*height*3 (иначе data.corrupt от Raster).

Приём стенда: run(data) принимает конверт
{"node": "encode_png", "width": .., "height": .., "rgb": "<base64 RGB>"}
и отдаёт ровный JSON {"node": "encode_png", "png": "<base64 PNG>",
"digest": ".."}; чужие данные проходят насквозь.
"""
from __future__ import annotations

import base64
import json
import struct
import zlib

from src.errors import EXIT_OK, ChevronError
from src.raster import MAX_PIXELS, MAX_SIDE, Raster

NODE = "encode_png"
SIGNATURE = b"\x89PNG\r\n\x1a\n"
ZLEVEL = 6


def _chunk(tag, body):
    """Чанк PNG: длина, тип, тело, CRC32."""
    crc = zlib.crc32(tag + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)


def _filtered(raw, width, height, channels=3):
    """Строки с байтом фильтра 0 (None): [0, пиксели строки] на каждую строку."""
    stride = width * channels
    out = bytearray()
    for y in range(height):
        out.append(0)
        out += raw[y * stride:(y + 1) * stride]
    return bytes(out)


def encode_png(raster, preserve_alpha=False):
    """Raster -> байты PNG RGB8 (непрозрачный; прозрачное — на белом фоне)."""
    if not isinstance(raster, Raster):
        raise ChevronError("params.invalid", "encode_png: ждётся Raster")
    width, height = raster.width, raster.height
    if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE) \
            or width * height > MAX_PIXELS:
        raise ChevronError("data.size", f"размер {width}x{height}")
    alpha = preserve_alpha and raster.alpha is not None
    opaque = raster if alpha or raster.is_opaque() else raster.flatten((255, 255, 255))
    raw = bytearray()
    if alpha:
        for i, value in enumerate(raster.alpha):
            raw.extend(raster.rgb[i * 3:i * 3 + 3])
            raw.append(value)
    else:
        raw = opaque.rgb
    channels = 4 if alpha else 3
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6 if alpha else 2, 0, 0, 0)
    idat = zlib.compress(_filtered(raw, width, height, channels), ZLEVEL)
    return (SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat)
            + _chunk(b"IEND", b""))


def _from_contract(obj):
    """Конверт узла: width, height, rgb (base64) -> Raster; ошибки конверта."""
    try:
        width = int(obj["width"])
        height = int(obj["height"])
        rgb = base64.b64decode(str(obj["rgb"]), validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise ChevronError("data.corrupt", f"конверт encode_png: {exc}") from exc
    if len(rgb) != width * height * 3:
        raise ChevronError("data.corrupt",
                           f"RGB {len(rgb)} != {width * height * 3}")
    return Raster(width, height, rgb, None)


def _envelope(data):
    """Конверт узла {"node": NODE, ...} -> словарь; чужие данные -> None."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) and obj.get("node") == NODE else None


def run(data):
    """Приём стенда: конверт с RGB -> PNG в base64 и отпечаток; чужое насквозь."""
    obj = _envelope(data)
    if obj is None:
        return bytes(data)
    raster = _from_contract(obj)
    png = encode_png(raster)
    summary = {"node": NODE, "png": base64.b64encode(png).decode("ascii"),
               "digest": raster.digest()}
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    return (text + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def _blocks(png):
    """Чанки PNG: [(длина, тип, тело, crc)] для проверки структуры."""
    pos, out = 8, []
    while pos + 12 <= len(png):
        length, tag = struct.unpack(">I4s", png[pos:pos + 8])
        body = png[pos + 8:pos + 8 + length]
        crc = struct.unpack(">I", png[pos + 8 + length:pos + 12 + length])[0]
        out.append((length, tag, body, crc))
        pos += 12 + length
    return out


def selftest():
    """Самопроверка: структура, детерминизм, альфа, отказы. -> 0 или 20."""
    r = Raster(2, 1, bytes((1, 2, 3, 4, 5, 6)))
    png = encode_png(r)
    blocks = _blocks(png)
    alpha_r = Raster(1, 1, bytes((0, 0, 0)), bytes((128,)))
    env = json.dumps({"node": NODE, "width": 1, "height": 1,
                      "rgb": base64.b64encode(bytes((7, 8, 9))).decode("ascii")})
    out = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    checks = [
        png[:8] == SIGNATURE,
        [tag for _, tag, _, _ in blocks] == [b"IHDR", b"IDAT", b"IEND"],
        all(zlib.crc32(tag + body) & 0xFFFFFFFF == crc
            for _, tag, body, crc in blocks),
        blocks[0][2] == struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0),
        zlib.decompress(blocks[1][2]) == bytes((0, 1, 2, 3, 4, 5, 6)),
        encode_png(Raster(2, 1, bytes((1, 2, 3, 4, 5, 6)))) == png,
        encode_png(alpha_r) == encode_png(Raster(1, 1, bytes((127, 127, 127)))),
        out == {"node": NODE, "digest": Raster(1, 1, bytes((7, 8, 9))).digest(),
                "png": out["png"]} and base64.b64decode(out["png"])[:8] == SIGNATURE,
        run(b"\x00\x01") == b"\x00\x01",
        run(b'{"node": "decode_png"}') == b'{"node": "decode_png"}',
        _raises("params.invalid", lambda: encode_png("не растр")),
        _raises("data.corrupt",
                lambda: run(b'{"node": "encode_png", "width": 2, "height": 2, '
                            b'"rgb": "AQID"}')),
        _raises("data.corrupt",
                lambda: run(b'{"node": "encode_png", "width": 1}')),
        _raises("data.corrupt",
                lambda: run(b'{"node": "encode_png", "width": 1, "height": 1, '
                            b'"rgb": "@@"}')),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка encode_png: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
