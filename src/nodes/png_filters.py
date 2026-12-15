"""Фильтры строк PNG и сборка PNG для самопроверок (спутник decode_png).

Фильтры 0..4 по стандарту PNG: 0 None, 1 Sub, 2 Up, 3 Average, 4 Paeth.
Все вычисления целочисленные (байт 0..255). Чужие данные в run() проходят
насквозь без изменений — это шаг-пропуск в цепочке стенда.
"""
from __future__ import annotations

import struct
import zlib

from src.errors import EXIT_OK

NODE = "png_filters"
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def paeth(a, b, c):
    """Предсказатель Paeth (фильтр 4): ближайший из a, b, c к a+b-c."""
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _predict(ft, left, up, ul):
    """Предсказание фильтра ft (0..4) по соседям: слева, сверху, слева-сверху."""
    if ft == 0:
        return 0
    if ft == 1:
        return left
    if ft == 2:
        return up
    if ft == 3:
        return (left + up) >> 1
    return paeth(left, up, ul)


def unfilter(raw, width, height, bpp):
    """Снять фильтры строк 0..4 -> сырые пиксели без байтов фильтра."""
    stride = width * bpp
    need = height * (stride + 1)
    if len(raw) != need:
        raise ValueError(f"данные {len(raw)} != {need}")
    out, prev, pos = bytearray(), bytearray(stride), 0
    for _ in range(height):
        ft = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += stride + 1
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ft in (3, 4):
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                ul = prev[i - bpp] if i >= bpp else 0
                pred = (left + prev[i]) >> 1 if ft == 3 else paeth(left, prev[i], ul)
                line[i] = (line[i] + pred) & 255
        elif ft != 0:
            raise ValueError(f"фильтр строки {ft} неизвестен")
        out += line
        prev = line
    return out


def filter_rows(rows, bpp, ft):
    """Закодировать строки фильтром ft (0..4) — обратная операция к unfilter."""
    out, prev = bytearray(), bytearray(len(rows[0]))
    for row in rows:
        line, enc = bytearray(row), bytearray()
        for i, val in enumerate(line):
            left = line[i - bpp] if i >= bpp else 0
            up = prev[i]
            ul = prev[i - bpp] if i >= bpp else 0
            enc.append((val - _predict(ft, left, up, ul)) & 255)
        out += bytes((ft,)) + enc
        prev = line
    return bytes(out)


def chunk(tag, body):
    """Чанк PNG: длина, тип, тело, CRC32."""
    crc = zlib.crc32(tag + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)


def make_png(width, height, ctype, raw, palette=None, trns=None, depth=8, inter=0):
    """Собрать PNG для самопроверок; raw — уже отфильтрованные строки."""
    ihdr = struct.pack(">IIBBBBB", width, height, depth, ctype, 0, 0, inter)
    out = SIGNATURE + chunk(b"IHDR", ihdr)
    if palette is not None:
        out += chunk(b"PLTE", bytes(palette))
    if trns is not None:
        out += chunk(b"tRNS", bytes(trns))
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def run(data):
    """Шаг-пропуск в цепочке стенда: чужие данные возвращаются как есть."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("png_filters: ждётся bytes")
    return bytes(data)


def selftest():
    """Самопроверка: фильтры 0..4 обратимы, пропуск run. -> 0 или 20."""
    rows = [bytes((10, 250, 30, 99, 1, 200)), bytes((0, 128, 255, 7, 8, 9))]
    checks = [unfilter(filter_rows(rows, 3, ft), 2, 2, 3) == b"".join(rows)
              for ft in range(5)]
    checks.append(run(b"abc") == b"abc")
    checks.append(len(chunk(b"IEND", b"")) == 12)
    ok = sum(1 for c in checks if c)
    print(f"самопроверка png_filters: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
