"""Подбор разных ниток из каталога и ручные замены палитры."""

from collections.abc import Mapping

from src.errors import ChevronError
from src.nodes.catalog import CATALOG, get_thread
from src.nodes.color_metric import nearest_thread, redmean_squared


class ThreadMapping(tuple):
    def __new__(cls, threads, palette=(), overrides=None):
        result = super().__new__(cls, threads)
        result.palette = tuple(palette)
        result.overrides = dict(overrides or {})
        return result

    @property
    def threads(self): return tuple(self)

    @property
    def ids(self): return tuple(thread.id for thread in self)

    @property
    def colors(self): return tuple(thread.rgb for thread in self)

    def __getitem__(self, key):
        if isinstance(key, str) and key in ("threads", "ids", "colors", "palette", "overrides"):
            return getattr(self, key)
        return super().__getitem__(key)


def _rgb(value):
    if isinstance(value, Mapping):
        value = value.get("rgb", value.get("hex", value.get("color")))
    if isinstance(value, str):
        raw = value.strip().lstrip("#")
        if len(raw) == 3: raw = "".join(c * 2 for c in raw)
        if len(raw) != 6:
            thread = get_thread(value)
            if thread is not None: return thread.rgb
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет палитры.")
        try:
            value = tuple(int(raw[i:i+2], 16) for i in (0, 2, 4))
        except ValueError as exc:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет палитры.") from exc
    if not isinstance(value, (tuple, list, bytes, bytearray)) or len(value) not in (3, 4):
        raise ChevronError("invalid_color", detail="Нужны три канала RGB палитры.")
    rgb = tuple(value[:3])
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgb):
        raise ChevronError("invalid_color", detail="Каналы RGB должны быть от 0 до 255.")
    return rgb


def _palette(value):
    if hasattr(value, "palette"):
        value = value.palette
    if isinstance(value, Mapping):
        value = value.get("palette", value.get("colors"))
    if value is None:
        return ()
    if isinstance(value, (str, bytes, bytearray)):
        value = (value,) if value else ()
    elif isinstance(value, (tuple, list)) and len(value) in (3, 4):
        if all(type(item) is int for item in value): value = (value,)
    if not isinstance(value, (tuple, list)):
        raise ChevronError("invalid_color", detail="Палитра должна быть списком цветов.")
    if len(value) > 16:
        raise ChevronError("invalid_color", detail="Палитра может содержать не больше 16 цветов.")
    colors = tuple(_rgb(item) for item in value)
    if len(set(colors)) != len(colors):
        raise ChevronError("invalid_color", detail="В палитре повторяется цвет.")
    return colors


def _target(value):
    if isinstance(value, Mapping):
        value = next((value[key] for key in ("thread_id", "thread", "id", "code", "to", "target",
                                             "hex", "rgb", "name", "color") if key in value), None)
    thread = get_thread(value)
    if thread is None:
        raise ChevronError("invalid_color", detail="Неизвестная нить в ручной замене.")
    return thread


def _source(value, palette, automatic):
    if isinstance(value, Mapping):
        value = next((value[key] for key in ("index", "palette_index", "from", "source", "color",
                                             "rgb", "hex") if key in value), None)
    if type(value) is int:
        if 0 <= value < len(palette): return value
        raise ChevronError("invalid_color", detail="Индекс цвета палитры вне диапазона.")
    if isinstance(value, str):
        key = value.strip().lower()
        for prefix in ("index:", "palette:", "color_", "p"):
            if key.startswith(prefix): key = key[len(prefix):]; break
        if key.isdigit(): return _source(int(key), palette, automatic)
        if key.startswith("#") or len(key) == 6:
            try:
                rgb = _rgb(value)
            except ChevronError:
                rgb = None
            if rgb in palette: return palette.index(rgb)
        thread = get_thread(value)
        if thread is not None:
            matches = [i for i, item in enumerate(automatic) if item.id == thread.id]
            if len(matches) == 1: return matches[0]
    if isinstance(value, (tuple, list, bytes, bytearray)):
        rgb = _rgb(value)
        if rgb in palette: return palette.index(rgb)
    raise ChevronError("invalid_color", detail="Неизвестный цвет палитры в ручной замене.")


def _records(value):
    if value is None: return []
    if isinstance(value, Mapping):
        source_keys = ("index", "palette_index", "from", "source", "color", "rgb", "hex")
        target_keys = ("thread_id", "thread", "id", "code", "to", "target")
        if any(key in value for key in source_keys) and any(key in value for key in target_keys):
            return [(value, value)]
        return list(value.items())
    if not isinstance(value, (tuple, list)):
        raise ChevronError("invalid_color", detail="Замены должны быть списком или объектом.")
    result = []
    for index, item in enumerate(value):
        if isinstance(item, Mapping): result.append((item, item))
        elif isinstance(item, (tuple, list)) and len(item) == 2: result.append(tuple(item))
        elif item is not None: result.append((index, item))
    return result


def _overrides(value, palette, automatic):
    result, used = {}, set()
    for source, target in _records(value):
        index = _source(source, palette, automatic)
        thread = _target(target)
        if index in result or thread.id in used:
            raise ChevronError("invalid_color",
                               detail="В ручных заменах повторяется цвет или нить.")
        result[index] = thread
        used.add(thread.id)
    return result


def _assign(palette, overrides, unique, exact):
    used = {thread.id for thread in overrides.values()}
    result = dict(overrides)
    if not unique:
        for index, rgb in enumerate(palette):
            if index not in result: result[index] = nearest_thread(rgb, exact=exact)
        return tuple(result[i] for i in range(len(palette)))
    edges = [(redmean_squared(rgb, thread.rgb), index, j, thread)
             for index, rgb in enumerate(palette) if index not in result
             for j, thread in enumerate(CATALOG) if thread.id not in used]
    for _, index, _, thread in sorted(edges, key=lambda item: item[:3]):
        if index not in result and thread.id not in used:
            result[index] = thread
            used.add(thread.id)
    return tuple(result[i] for i in range(len(palette)))


def map_threads(palette, overrides=None, *, unique=True, exact=True):
    colors = _palette(palette)
    automatic = tuple(nearest_thread(rgb, exact=True) for rgb in colors)
    replacements = _overrides(overrides, colors, automatic)
    return ThreadMapping(_assign(colors, replacements, unique, exact), colors, replacements)


def map_thread(value, exact=False):
    return nearest_thread(_rgb(value), exact=exact)


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Mapping) and "palette" in value:
        return map_threads(value["palette"], value.get("overrides"),
                           unique=value.get("unique", True), exact=value.get("exact", True))
    if isinstance(value, (tuple, list)) and len(value) == 2 and isinstance(value[1], Mapping):
        return map_threads(value[0], value[1])
    return map_threads(value)


map_palette = map_threads
match_threads = map_threads
__all__ = ["ThreadMapping", "map_threads", "map_palette", "match_threads", "map_thread", "run"]
