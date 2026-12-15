"""Сборка цветов, узора и фона в одну картинку."""

from collections.abc import Mapping

from src.errors import ChevronError
from src.nodes.catalog import get_thread
from src.nodes.fills import get
from src.nodes.map_threads import map_threads
from src.nodes.quantize import TRANSPARENT, quantize
from src.nodes.stitch import StitchKernel
from src.params import merge_style
from src.raster import Raster


def _rgba(value):
    if value is None: return (0, 0, 0, 0)
    if isinstance(value, Mapping): value = value.get("rgba", value.get("rgb", value.get("hex")))
    if isinstance(value, str):
        thread = get_thread(value)
        if thread is not None: return (*thread.rgb, 255)
        raw = value.strip().lstrip("#")
        if len(raw) in (3, 4): raw = "".join(c * 2 for c in raw)
        if len(raw) not in (6, 8):
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет фона.")
        try: value = tuple(int(raw[i:i+2], 16) for i in range(0, len(raw), 2))
        except ValueError as exc:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет фона.") from exc
    if type(value) is int and 0 <= value <= 255: value = (value, value, value, 255)
    if not isinstance(value, (tuple, list, bytes, bytearray)) or len(value) not in (3, 4):
        raise ChevronError("invalid_color", detail="Фон должен содержать три или четыре канала.")
    rgba = tuple(value) if len(value) == 4 else (*value, 255)
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgba):
        raise ChevronError("invalid_color", detail="Каналы фона должны быть от 0 до 255.")
    return rgba


def _size(width, height):
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ChevronError("invalid_size", detail="Ширина и высота должны быть положительными.")
    return width, height


def _data(value, labels, width, height):
    if isinstance(value, Raster): value = quantize(value)
    if hasattr(value, "palette") and hasattr(value, "labels"):
        return value.palette, value.labels, value.width, value.height, getattr(value, "alpha", None)
    if isinstance(value, Mapping):
        palette = value.get("palette", value.get("colors"))
        labels = value.get("labels", value.get("indices"))
        return (palette, labels, value.get("width", width), value.get("height", height),
                value.get("alpha"))
    if isinstance(value, (tuple, list)) and len(value) == 4 and labels is None:
        return value[0], value[1], value[2], value[3], None
    if isinstance(value, (tuple, list)) and len(value) == 2 and labels is None:
        return value[0], value[1], width, height, None
    return value, labels, width, height, None


def _palette(value):
    if value is None: return ()
    if isinstance(value, (tuple, list)) and len(value) in (3, 4):
        if all(type(item) is int for item in value): value = (value,)
    if not isinstance(value, (tuple, list)) or len(value) > 16:
        raise ChevronError("invalid_color", detail="Палитра должна содержать от 0 до 16 цветов.")
    return tuple(value)


def _labels(value, count):
    if not isinstance(value, (bytes, bytearray, memoryview, tuple, list)) or len(value) != count:
        raise ChevronError("invalid_size", detail="Число меток не совпадает с размером картинки.")
    if any(type(item) is not int or not 0 <= item <= 255 for item in value):
        raise ChevronError("invalid_color", detail="Метка должна быть числом от 0 до 255.")
    return bytes(value)


def _alpha(value, labels):
    if value is None:
        return bytes(0 if label == TRANSPARENT else 255 for label in labels)
    if not isinstance(value, (bytes, bytearray, memoryview, tuple, list)):
        raise ChevronError("invalid_size", detail="Число значений альфы не совпадает с картинкой.")
    if len(value) != len(labels):
        raise ChevronError("invalid_size", detail="Число значений альфы не совпадает с картинкой.")
    if any(type(item) is not int or not 0 <= item <= 255 for item in value):
        raise ChevronError("invalid_color", detail="Альфа должна быть от 0 до 255.")
    return bytes(value)


def _thread(value):
    if isinstance(value, Mapping): return _rgba(value)[:3]
    thread = get_thread(value) if isinstance(value, (str, int)) else None
    if thread is not None: return thread.rgb
    return _rgba(value)[:3]


def _threads(palette, threads):
    if threads is None: return tuple(item.rgb for item in map_threads(palette))
    if isinstance(threads, Mapping):
        return tuple(item.rgb for item in map_threads(palette, threads))
    if not isinstance(threads, (tuple, list)) or len(threads) != len(palette):
        raise ChevronError("invalid_color", detail="Число ниток не совпадает с палитрой.")
    return tuple(_thread(item) for item in threads)


def _blend(foreground, alpha, background):
    if alpha == 255: return (*foreground, 255)
    if alpha == 0: return background
    inv = 255 - alpha
    out_alpha = alpha * 255 + background[3] * inv
    if not out_alpha: return (0, 0, 0, 0)
    rgb = tuple((foreground[i] * alpha * 255 + background[i] * background[3] * inv
                 + out_alpha // 2) // out_alpha for i in range(3))
    return (*rgb, (out_alpha + 127) // 255)


def _gap(thread, background, style):
    amount = style["gap_bg"]
    if not background[3]: return tuple(int(channel * (1 - amount)) for channel in thread)
    return tuple(int(background[i] * (1 - amount) + thread[i] * amount * 0.2) for i in range(3))


def _mask(context, index, count):
    mask = context.get("mask")
    if mask is None: return True
    if not isinstance(mask, (bytes, bytearray, memoryview, tuple, list)) or len(mask) != count:
        raise ChevronError("invalid_size", detail="Маска не совпадает с размером картинки.")
    return bool(mask[index])


def render_fill(value, labels=None, width=None, height=None, *, threads=None, fill="chevron_satin",
                style=None, background=(0, 0, 0, 0), context=None, **options):
    palette, labels, width, height, alpha = _data(value, labels, width, height)
    width, height = _size(width, height)
    palette = _palette(palette)
    labels = _labels(labels, width * height)
    if any(label != TRANSPARENT and label >= len(palette) for label in labels):
        raise ChevronError("invalid_color", detail="Метка цвета отсутствует в палитре.")
    alpha = _alpha(alpha, labels)
    colors = _threads(palette, threads)
    wrapped = isinstance(style, Mapping) and any(key in style for key in
                                                ("stitch", "style", "calibration"))
    style = merge_style(style) if wrapped else merge_style(style=style)
    bg = _rgba(background)
    strategy = get(fill) if isinstance(fill, str) else fill
    if not callable(getattr(strategy, "sample", None)) and not callable(strategy):
        raise ChevronError("invalid_params", detail="Узор должен предоставлять sample.")
    method = getattr(strategy, "sample", strategy)
    ctx = dict(context) if isinstance(context, Mapping) else {}
    ctx.update(options)
    ctx.update(width=width, height=height, style=style)
    angle = ctx.get("angle", getattr(strategy, "angle", 0))
    step = ctx.get("stitch_width", ctx.get("step", getattr(strategy, "step", 4)))
    kernel = StitchKernel(style, angle, step)
    out = Raster.blank(width, height, bg)
    for index, label in enumerate(labels):
        if label == TRANSPARENT or not _mask(ctx, index, len(labels)): continue
        x, y = index % width, index // width
        sample = method(x, y, ctx)
        color = kernel.shade(sample, colors[label]) if sample is not None else None
        if color is None: color = _gap(colors[label], bg, style)
        rgba = _blend(color, alpha[index], bg)
        start = index * 3
        out.rgb[start:start + 3] = bytes(rgba[:3])
        out.alpha[index] = rgba[3]
    return out


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    if isinstance(value, Mapping):
        source = value.get("image", value.get("value", value.get("source", value)))
        options = {key: value[key] for key in ("threads", "fill", "style", "background", "context")
                   if key in value}
        return render_fill(source, **options)
    return render_fill(value)


render = render_fill
__all__ = ["render_fill", "render", "run"]
