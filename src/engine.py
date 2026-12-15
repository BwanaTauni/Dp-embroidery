"""Полный путь: вход, подгонка, нитки, отрисовка и три файла результата."""

import hashlib
from collections.abc import Mapping
from pathlib import Path

from src.errors import ChevronError
from src.nodes.encode_png import encode_png
from src.nodes.load_image import load_image, sniff_format
from src.nodes.map_threads import map_threads
from src.nodes.quantize import quantize
from src.nodes.render_fill import render_fill
from src.params import parse_request
from src.raster import Raster
from src.resample import resample
from src.textio import canonical_json_bytes, write_bytes

FILES = {"before": "before.png", "after": "after.png", "result": "result.json"}
_IMAGE_SUFFIXES = {".png", ".bmp", ".ppm", ".pgm", ".pbm", ".svg"}


class EngineResult(dict):
    def __init__(self, before, after, result, files, before_bytes, after_bytes, json_bytes):
        super().__init__(before=before, after=after, result=result, files=files,
                         before_bytes=before_bytes, after_bytes=after_bytes, json_bytes=json_bytes)

    def __getattr__(self, key):
        try: return self[key]
        except KeyError as exc: raise AttributeError(key) from exc

    @property
    def metadata(self): return self["result"]


def _request(value):
    if value is None: return parse_request({"version": 1})
    if isinstance(value, Raster): return parse_request({"version": 1, "input": value})
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if raw.lstrip().startswith(b"{"): return parse_request(raw)
        return parse_request({"version": 1, "input": raw})
    if isinstance(value, (str, Path)) and not (isinstance(value, str) and
                                                value.lstrip().startswith("{")):
        path = Path(value)
        if path.suffix.lower() == ".json":
            try: text = path.read_text(encoding="utf-8")
            except OSError as exc:
                code = "input_not_found" if isinstance(exc, FileNotFoundError) else "input_read"
                raise ChevronError(code, detail=str(exc)) from exc
            return parse_request(text)
        if path.suffix.lower() in _IMAGE_SUFFIXES or path.is_file():
            return parse_request({"version": 1, "input": path})
    return parse_request(value)


def _source(request, override):
    source = override
    if source is None:
        source = next((request[key] for key in ("input", "input_path", "source", "image", "file")
                       if request.get(key) is not None), None)
    format_name = request.get("format")
    if isinstance(source, Mapping):
        format_name = source.get("format", format_name)
        source = next((source[key] for key in ("data", "path", "file", "value")
                       if source.get(key) is not None), None)
    if source is None or isinstance(source, str) and not source.strip():
        raise ChevronError("input_not_found", detail="Не указан входной файл.")
    return source, format_name


def _output(request, override):
    value = override if override is not None else next(
        (request[key] for key in ("output", "output_dir", "out", "destination")
         if request.get(key) is not None), ".")
    if isinstance(value, Mapping):
        value = value.get("dir", value.get("directory", value.get("path", ".")))
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ChevronError("invalid_params", detail="Папка результата должна быть путём.")
    return Path(value)


def _background(value):
    if value is None: return (255, 255, 255, 255)
    if isinstance(value, Mapping): return _background(value.get("rgba", value.get("rgb",
                                                                       value.get("hex"))))
    if isinstance(value, str):
        names = {"white": (255,255,255,255), "black": (0,0,0,255),
                 "transparent": (0,0,0,0)}
        if value.lower() in names: return names[value.lower()]
        raw = value.strip().lstrip("#")
        if len(raw) in (3, 4): raw = "".join(c * 2 for c in raw)
        if len(raw) not in (6, 8):
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет фона.")
        try: value = tuple(int(raw[i:i+2], 16) for i in range(0, len(raw), 2))
        except ValueError as exc:
            raise ChevronError("invalid_color", detail="Неверный HEX-цвет фона.") from exc
    if not isinstance(value, (tuple, list, bytes, bytearray)) or len(value) not in (3, 4):
        raise ChevronError("invalid_color", detail="Фон должен содержать три или четыре канала.")
    rgba = tuple(value) if len(value) == 4 else (*value, 255)
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgba):
        raise ChevronError("invalid_color", detail="Каналы фона должны быть от 0 до 255.")
    return rgba


def _fit(raster, request, background):
    width, height = request.get("width"), request.get("height")
    if width is None and height is None: return raster
    if width is None: width = max(1, int(raster.width * height / raster.height + 0.5))
    if height is None: height = max(1, int(raster.height * width / raster.width + 0.5))
    return resample(raster, width, height, request["fit"], background)


def _fill(request):
    stitch = request.get("stitch", {})
    value = request.get("fill", stitch.get("fill", stitch.get("pattern", "chevron_satin")))
    context = {}
    if isinstance(value, Mapping):
        context.update(value.get("options", {}))
        value = value.get("name", "chevron_satin")
    for source in (stitch, request):
        for key in ("angle", "angle_deg", "step", "spacing", "row_height", "length",
                    "stitch_length", "slope", "seed", "gap", "stitch_width"):
            if key in source: context[key] = source[key]
    if not isinstance(value, str) or not value.strip():
        raise ChevronError("invalid_params", detail="Имя узора должно быть непустым.")
    return value, context


def _format(source, explicit):
    if explicit: return str(explicit).lower().lstrip(".")
    if isinstance(source, (str, Path, bytes, bytearray, memoryview)):
        return sniff_format(source)
    return None


def _metadata(request, quantized, threads, before, after, fill, format_name):
    palette = []
    for index, (rgb, thread) in enumerate(zip(quantized.palette, threads)):
        palette.append({"index": index, "rgb": list(rgb), "count": quantized.counts[index],
                        "thread": {"id": thread.id, "name": thread.name, "name_ru": thread.name_ru,
                                   "hex": thread.hex, "rgb": list(thread.rgb)}})
    overrides = [{"index": index, "thread": thread.id}
                 for index, thread in sorted(getattr(threads, "overrides", {}).items())]
    return {"version": 1, "format": format_name, "width": quantized.width,
            "height": quantized.height, "fit": request["fit"], "fill": fill,
            "requested_colors": request["colors"], "color_count": len(palette),
            "transparent_pixels": quantized.transparent_count, "palette": palette,
            "overrides": overrides, "style": request["style"], "files": dict(FILES),
            "sha256": {"before": hashlib.sha256(before).hexdigest(),
                       "after": hashlib.sha256(after).hexdigest()}}


def _write(directory, before, after, result):
    try: directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ChevronError("output_write", detail=str(exc)) from exc
    paths = {key: str(directory / name) for key, name in FILES.items()}
    write_bytes(paths["before"], before)
    write_bytes(paths["after"], after)
    write_bytes(paths["result"], result)
    return paths


def render(request=None, input_value=None, output_dir=None, *, write=True):
    request = _request(request)
    source, format_name = _source(request, input_value)
    format_name = _format(source, format_name)
    original = load_image(source, format_name)
    background = _background(request.get("background", (255, 255, 255, 255)))
    fitted = _fit(original, request, background)
    quantized = quantize(fitted, request["colors"])
    threads = map_threads(quantized.palette, request.get("overrides"))
    fill, context = _fill(request)
    after = render_fill(quantized, threads=threads, fill=fill, style=request["style"],
                        background=background, context=context)
    before_bytes = encode_png(fitted, background=background[:3])
    after_bytes = encode_png(after, background=background[:3])
    metadata = _metadata(request, quantized, threads, before_bytes, after_bytes, fill, format_name)
    json_bytes = canonical_json_bytes(metadata) + b"\n"
    directory = _output(request, output_dir)
    paths = {key: str(directory / name) for key, name in FILES.items()}
    if write: paths = _write(directory, before_bytes, after_bytes, json_bytes)
    return EngineResult(fitted, after, metadata, paths, before_bytes, after_bytes, json_bytes)


def run(value=None, input_value=None, output_dir=None, **options):
    return render(value, input_value, output_dir, **options)


engine = render
process = render
__all__ = ["FILES", "EngineResult", "render", "engine", "process", "run"]
