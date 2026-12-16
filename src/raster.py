"""Растр движка Chevron Stitch Renderer: пиксели RGB + альфа, маска, фон, отпечаток.

Модель пикселя: R, G, B — байты 0..255; альфа — байт 0..255, где 0 —
полностью прозрачный, 255 — непрозрачный. Если альфа не задана (alpha=None),
растр считается целиком непрозрачным: это экономит память и ускоряет сборку.

Отпечаток (digest) детерминирован: sha256 от канонических байтов
«RAS1» + ширина и высота по 4 байта (старший байт вперёд) + признак альфы
+ пиксели RGB + (если есть) альфа. Одинаковый растр даёт одинаковый отпечаток
на любой машине.

Наложение на фон (flatten) — целочисленное, без плавающей точки:
канал = (канал * альфа + фон * (255 - альфа) + 127) // 255.
"""
from __future__ import annotations

import hashlib
import struct

from src.errors import EXIT_OK, ChevronError

MAX_SIDE = 16384
MAX_PIXELS = 36_000_000
MAGIC = b"RAS1"
MASK_THRESHOLD = 128


def _check_dims(width, height):
    """Ширина и высота: целые (не bool), 1..MAX_SIDE, площадь в пределах лимита."""
    for side in (width, height):
        if type(side) is not int or side < 1 or side > MAX_SIDE:
            raise ChevronError("data.size", f"размер {width}x{height}")
    if width * height > MAX_PIXELS:
        raise ChevronError("data.size", f"площадь {width * height} > {MAX_PIXELS}")


def _check_color(color):
    """Цвет (r, g, b): три целых 0..255. -> кортеж."""
    ok = (isinstance(color, (tuple, list)) and len(color) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in color))
    if not ok:
        raise ChevronError("params.range", f"цвет {color!r}")
    return tuple(color)


class Raster:
    """Изображение RGB + необязательная альфа; байты не меняются после сборки."""

    def __init__(self, width, height, rgb, alpha=None):
        _check_dims(width, height)
        self.width, self.height = width, height
        self.rgb = bytearray(rgb)
        need = width * height * 3
        if len(self.rgb) != need:
            raise ChevronError("data.corrupt", f"RGB {len(self.rgb)} != {need}")
        self.alpha = None if alpha is None else bytearray(alpha)
        if self.alpha is not None and len(self.alpha) != width * height:
            raise ChevronError("data.corrupt",
                               f"альфа {len(self.alpha)} != {width * height}")

    @classmethod
    def solid(cls, width, height, color=(0, 0, 0), alpha=255):
        """Одноцветный растр; alpha=255 даёт растр без альфа-канала."""
        r, g, b = _check_color(color)
        if type(alpha) is not int or not 0 <= alpha <= 255:
            raise ChevronError("params.range", f"альфа {alpha!r}")
        rgb = bytes((r, g, b)) * (width * height)
        buf = None if alpha == 255 else bytes([alpha]) * (width * height)
        return cls(width, height, rgb, buf)

    @classmethod
    def blank(cls, width, height):
        """Полностью прозрачный растр (заготовка для наложения и полей)."""
        return cls(width, height, bytes(width * height * 3),
                   bytes(width * height))

    def is_opaque(self):
        """True, если все пиксели непрозрачны."""
        return self.alpha is None or min(self.alpha) == 255

    def pixel(self, x, y):
        """Пиксель (r, g, b, a); координаты внутри 0..width-1, 0..height-1."""
        i = y * self.width + x
        j = i * 3
        a = 255 if self.alpha is None else self.alpha[i]
        return self.rgb[j], self.rgb[j + 1], self.rgb[j + 2], a

    def set_pixel(self, x, y, r, g, b, a=255):
        """Записать пиксель; при a < 255 у растра появляется альфа-канал."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ChevronError("params.range", f"пиксель ({x}, {y}) вне растра")
        _check_color((r, g, b))
        if type(a) is not int or not 0 <= a <= 255:
            raise ChevronError("params.range", f"альфа {a!r}")
        i = y * self.width + x
        j = i * 3
        self.rgb[j], self.rgb[j + 1], self.rgb[j + 2] = r, g, b
        if self.alpha is None and a != 255:
            self.alpha = bytearray([255]) * (self.width * self.height)
        if self.alpha is not None:
            self.alpha[i] = a

    def mask(self, threshold=MASK_THRESHOLD):
        """Маска прозрачности: 1 — непрозрачный пиксель (альфа >= порога)."""
        n = self.width * self.height
        if self.alpha is None:
            return bytearray([1]) * n
        return bytearray(1 if a >= threshold else 0 for a in self.alpha)

    def flatten(self, background=(255, 255, 255)):
        """Наложить растр на однотонный фон -> непрозрачный растр."""
        bg = _check_color(background)
        if self.is_opaque():
            return Raster(self.width, self.height, bytes(self.rgb), None)
        n = self.width * self.height
        rgb, alpha = self.rgb, self.alpha
        out = bytearray(n * 3)
        for i in range(n):
            a = alpha[i]
            inv, j = 255 - a, i * 3
            out[j] = (rgb[j] * a + bg[0] * inv + 127) // 255
            out[j + 1] = (rgb[j + 1] * a + bg[1] * inv + 127) // 255
            out[j + 2] = (rgb[j + 2] * a + bg[2] * inv + 127) // 255
        return Raster(self.width, self.height, out, None)

    def copy(self):
        """Полная копия растра (буферы независимы)."""
        alpha = None if self.alpha is None else bytes(self.alpha)
        return Raster(self.width, self.height, bytes(self.rgb), alpha)

    def canonical_bytes(self):
        """Канонические байты для отпечатка: MAGIC, размеры, альфа, пиксели."""
        head = struct.pack(">II", self.width, self.height)
        flag = b"\x01" if self.alpha is not None else b"\x00"
        body = bytes(self.rgb) + (b"" if self.alpha is None else bytes(self.alpha))
        return MAGIC + head + flag + body

    def digest(self):
        """Отпечаток sha256 (шестнадцатеричная строка, нижний регистр)."""
        return hashlib.sha256(self.canonical_bytes()).hexdigest()


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: пиксели, маска, фон, отпечаток, отказы. -> 0 или 20."""
    r = Raster.solid(2, 2, (10, 20, 30))
    b = Raster.blank(2, 2)
    half = Raster(1, 1, b"\x00\x00\x00", b"\x80")
    copy = r.copy()
    copy.set_pixel(0, 0, 1, 2, 3)
    checks = [
        r.pixel(1, 1) == (10, 20, 30, 255) and r.is_opaque(),
        len(r.rgb) == 12 and r.alpha is None,
        b.mask() == bytearray([0, 0, 0, 0]) and not b.is_opaque(),
        r.mask() == bytearray([1, 1, 1, 1]) and b.pixel(0, 0) == (0, 0, 0, 0),
        half.flatten((255, 255, 255)).pixel(0, 0) == (127, 127, 127, 255),
        b.flatten((9, 8, 7)).pixel(0, 0) == (9, 8, 7, 255),
        r.flatten().pixel(0, 0) == (10, 20, 30, 255),
        r.digest() == Raster.solid(2, 2, (10, 20, 30)).digest(),
        len(r.digest()) == 64 and r.digest() != copy.digest(),
        r.pixel(0, 0) == (10, 20, 30, 255) and b.rgb != b"\x01" * 12,
        Raster.solid(1, 1, (1, 2, 3), 0).mask() == bytearray([0]),
        Raster.solid(1, 1, (1, 2, 3), 128).mask() == bytearray([1]),
        half.canonical_bytes()[:13]
        == b"RAS1\x00\x00\x00\x01\x00\x00\x00\x01\x01",
        _raises("data.size", lambda: Raster(0, 5, b"")),
        _raises("data.size", lambda: Raster(True, 1, b"\x00\x00\x00")),
        _raises("data.size", lambda: Raster(MAX_SIDE + 1, 1, b"")),
        _raises("data.corrupt", lambda: Raster(2, 2, b"\x00" * 11)),
        _raises("data.corrupt", lambda: Raster(2, 2, b"\x00" * 12, b"\xff")),
        _raises("params.range", lambda: Raster.solid(1, 1, (0, 0, 256))),
        _raises("params.range", lambda: Raster.solid(1, 1, (0, 0, 0), 300)),
        _raises("params.range", lambda: half.flatten((1, 2))),
        _raises("params.range", lambda: r.set_pixel(5, 0, 0, 0, 0)),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка raster: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
