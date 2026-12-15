"""Картинка в RGB с отдельной прозрачностью и стабильным отпечатком."""

import hashlib
import struct

from src.errors import ChevronError

def _dimension(value, name):
    if type(value) is not int or value <= 0:
        raise ChevronError("invalid_size", detail=f"{name} должно быть положительным целым.")
    return value

def _channels(value, name):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    try:
        flat = []
        for item in value:
            if isinstance(item, (tuple, list)):
                flat.extend(item)
            else:
                flat.append(item)
        return bytes(flat)
    except (TypeError, ValueError) as exc:
        raise ChevronError("invalid_color", detail=f"{name}: нужны числа от 0 до 255.") from exc

def _color(value):
    if type(value) is int:
        raw = bytes([value]) * 3 if 0 <= value <= 255 else None
    else:
        raw = _channels(value, "цвет")
    if raw is None or len(raw) not in (3, 4):
        raise ChevronError("invalid_color", detail="Цвет должен содержать 3 или 4 канала.")
    return tuple(raw[:3])

def _repeat(raw, channels, count):
    return raw * count if len(raw) == channels and count > 1 else raw

def _split_rgba(raw):
    rgb = bytearray(raw)
    del rgb[3::4]
    return rgb, bytearray(raw[3::4])

class Raster:
    """RGB и альфа по строкам; альфа 0 прозрачна, 255 непрозрачна."""

    def __init__(self, width, height, rgb=None, alpha=None, *, rgba=None,
                 pixels=None, data=None):
        self.width = _dimension(width, "Ширина")
        self.height = _dimension(height, "Высота")
        count = self.width * self.height
        sources = [value for value in (rgb, rgba, pixels, data) if value is not None]
        if len(sources) > 1:
            raise ChevronError("invalid_color", detail="Укажите только один источник пикселей.")
        source = sources[0] if sources else None
        if rgba is not None and alpha is not None:
            raise ChevronError("invalid_color", detail="RGBA уже содержит альфу.")
        if source is None:
            self.rgb = bytearray(count * 3)
            self.alpha = bytearray([255]) * count
        else:
            raw = _channels(source, "пиксели")
            if rgba is not None:
                raw = _repeat(raw, 4, count)
                if len(raw) != count * 4:
                    raise ChevronError("invalid_color", detail="Неверное число каналов RGBA.")
                self.rgb, self.alpha = _split_rgba(raw)
            elif alpha is None and (len(raw) == count * 4 or len(raw) == 4):
                self.rgb, self.alpha = _split_rgba(_repeat(raw, 4, count))
            else:
                raw = _repeat(raw, 3, count)
                if len(raw) != count * 3:
                    raise ChevronError("invalid_color", detail="Неверное число каналов RGB.")
                self.rgb = bytearray(raw)
                self.alpha = bytearray([255]) * count
        if alpha is not None:
            if type(alpha) is int and 0 <= alpha <= 255:
                self.alpha = bytearray([alpha]) * count
            else:
                raw = _channels(alpha, "альфа")
                if len(raw) == 1 and count > 1:
                    raw *= count
                if len(raw) != count:
                    raise ChevronError("invalid_color", detail="Неверное число значений альфы.")
                self.alpha = bytearray(raw)

    @classmethod
    def from_rgb(cls, width, height, rgb, alpha=None): return cls(width, height, rgb, alpha)

    @classmethod
    def from_rgba(cls, width, height, rgba): return cls(width, height, rgba=rgba)

    @classmethod
    def blank(cls, width, height, color=(0, 0, 0, 255)):
        raw = (_channels([color], "цвет") * 3 + b"\xff" if isinstance(color, int)
               else _channels(color, "цвет"))
        if len(raw) == 3:
            raw += b"\xff"
        if len(raw) != 4:
            raise ChevronError("invalid_color", detail="Цвет должен содержать 3 или 4 канала.")
        return cls(width, height, rgba=raw)

    @property
    def size(self): return self.width, self.height

    @property
    def pixel_count(self): return self.width * self.height

    @property
    def rgba(self):
        out = bytearray(self.pixel_count * 4)
        out[0::4] = self.rgb[0::3]
        out[1::4] = self.rgb[1::3]
        out[2::4] = self.rgb[2::3]
        out[3::4] = self.alpha
        return bytes(out)

    @property
    def data(self): return self.rgba

    @property
    def pixels(self): return tuple(self.get_pixel(i) for i in range(self.pixel_count))

    def _index(self, x, y):
        if type(x) is not int or type(y) is not int:
            raise IndexError("Координаты должны быть целыми")
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("Пиксель вне картинки")
        return y * self.width + x

    def _key(self, key):
        if type(key) is int:
            if not 0 <= key < self.pixel_count:
                raise IndexError("Пиксель вне картинки")
            return key
        if isinstance(key, tuple) and len(key) == 2:
            return self._index(*key)
        raise TypeError("Ключ пикселя: индекс или (x, y)")

    def get_pixel(self, x, y=None):
        index = self._key(x) if y is None else self._index(x, y)
        start = index * 3
        return (*self.rgb[start:start + 3], self.alpha[index])

    def get_rgb(self, x, y=None): return self.get_pixel(x, y)[:3]

    def get_alpha(self, x, y=None): return self.get_pixel(x, y)[3]

    def set_pixel(self, x, y, color):
        index = self._index(x, y)
        raw = (_channels([color], "цвет") * 3 if isinstance(color, int)
               else _channels(color, "цвет"))
        if len(raw) not in (3, 4):
            raise ChevronError("invalid_color", detail="Пиксель должен иметь 3 или 4 канала.")
        start = index * 3
        self.rgb[start:start + 3] = raw[:3]
        if len(raw) == 4:
            self.alpha[index] = raw[3]

    def set_alpha(self, x, y, alpha):
        if type(alpha) is not int or not 0 <= alpha <= 255:
            raise ChevronError("invalid_color", detail="Альфа должна быть от 0 до 255.")
        self.alpha[self._index(x, y)] = alpha

    def __getitem__(self, key): return self.get_pixel(self._key(key))

    def __setitem__(self, key, color):
        index = self._key(key)
        self.set_pixel(index % self.width, index // self.width, color)

    def __len__(self): return self.pixel_count

    def __iter__(self): return (self.get_pixel(i) for i in range(self.pixel_count))

    def mask(self, threshold=0):
        if type(threshold) is not int or not 0 <= threshold <= 255:
            raise ChevronError("invalid_color", detail="Порог маски должен быть от 0 до 255.")
        return bytes(255 if alpha > threshold else 0 for alpha in self.alpha)

    @property
    def alpha_mask(self): return self.mask()

    def flatten_rgb(self, background=(255, 255, 255)):
        bg = _color(background)
        out = bytearray(len(self.rgb))
        for index, alpha in enumerate(self.alpha):
            inv = 255 - alpha
            for channel in range(3):
                pos = index * 3 + channel
                out[pos] = (self.rgb[pos] * alpha + bg[channel] * inv + 127) // 255
        return bytes(out)

    def flatten(self, background=(255, 255, 255), *, bg=None):
        if bg is not None:
            background = bg
        return Raster(self.width, self.height, self.flatten_rgb(background), alpha=255)

    def digest(self, *, include_size=True):
        digest = hashlib.sha256()
        if include_size:
            digest.update(struct.pack(">II", self.width, self.height))
        digest.update(self.rgba)
        return digest.hexdigest()

    def sha256(self, *, include_size=True): return self.digest(include_size=include_size)

    def copy(self): return Raster(self.width, self.height, self.rgb, self.alpha)

    def to_rgb(self): return bytes(self.rgb)

    def to_rgba(self): return self.rgba

    def __eq__(self, other):
        if isinstance(other, Raster):
            return self.size == other.size and self.rgb == other.rgb and self.alpha == other.alpha
        if isinstance(other, (bytes, bytearray, memoryview)):
            return bytes(other) in (bytes(self.rgb), self.rgba)
        return NotImplemented

    def __repr__(self): return f"Raster(width={self.width}, height={self.height})"

def mask(raster, threshold=0): return raster.mask(threshold)

def flatten(raster, background=(255, 255, 255)): return raster.flatten(background)

def digest(raster, *, include_size=True): return raster.digest(include_size=include_size)

sha256 = digest
__all__ = ["Raster", "mask", "flatten", "digest", "sha256"]
