"""Рисование SVG: заливка по строкам, обводка и сглаживание 2×2."""

import math
import re

from src.errors import ChevronError
from src.raster import Raster
from src.nodes.svg_arc import arc_to_cubics
from src.nodes.svg_scene import Scene, parse_svg
from src.nodes.svg_xform import apply_transform
_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_NAMES = {"black": (0,0,0), "white": (255,255,255), "red": (255,0,0),
          "green": (0,128,0), "blue": (0,0,255), "yellow": (255,255,0),
          "cyan": (0,255,255), "magenta": (255,0,255), "gray": (128,128,128),
          "grey": (128,128,128), "orange": (255,165,0), "purple": (128,0,128),
          "pink": (255,192,203), "brown": (165,42,42), "lime": (0,255,0),
          "navy": (0,0,128), "teal": (0,128,128)}
def _num(value, default=0.0):
    match = _NUMBER.search(str(value)) if value is not None else None
    return float(match.group()) if match else default
def _color(value, current="black"):
    value = str(value or "black").strip().lower()
    if value == "currentcolor":
        value = str(current).strip().lower()
    if value in ("none", "transparent"):
        return 0, 0, 0, 0
    if value.startswith("#"):
        raw = value[1:]
        if len(raw) == 3:
            raw = "".join(c * 2 for c in raw)
        if len(raw) == 6:
            return tuple(int(raw[i:i+2], 16) for i in (0, 2, 4)) + (255,)
    if value.startswith(("rgb(", "rgba(")):
        parts = [part.strip() for part in value[value.find("(")+1:-1].split(",")]
        if len(parts) >= 3:
            rgb = [min(255, max(0, int(float(p[:-1])*255/100+0.5))) if p.endswith("%")
                   else min(255, max(0, int(float(p)+0.5))) for p in parts[:3]]
            alpha = int(float(parts[3])*255+0.5) if len(parts) == 4 else 255
            return (*rgb, min(255, max(0, alpha)))
    return (*_NAMES.get(value, (0, 0, 0)), 255)
def _cubic(p0, c1, c2, p1):
    out = []
    for i in range(1, 17):
        t = i / 16
        u = 1 - t
        out.append((u**3*p0[0]+3*u*u*t*c1[0]+3*u*t*t*c2[0]+t**3*p1[0],
                    u**3*p0[1]+3*u*u*t*c1[1]+3*u*t*t*c2[1]+t**3*p1[1]))
    return out
def _quad(p0, c, p1):
    return [((1-i/16)**2*p0[0]+2*(1-i/16)*(i/16)*c[0]+(i/16)**2*p1[0],
             (1-i/16)**2*p0[1]+2*(1-i/16)*(i/16)*c[1]+(i/16)**2*p1[1])
            for i in range(1, 17)]
def _reflect(point, control, prev, allowed):
    return (2*point[0]-control[0], 2*point[1]-control[1]) if prev in allowed and control else point
def _path(commands):
    paths, points = [], []
    current = start = (0.0, 0.0)
    previous, cprev, qprev = "", None, None
    for command in commands:
        name, args = command.command, command.args
        if name == "M":
            if points: paths.append((points, False))
            points = [tuple(args)]
            current = start = points[-1]
        elif name == "Z":
            if points:
                if points[-1] != start: points.append(start)
                paths.append((points, True))
                points = []
            current = start
        elif name in ("L", "H", "V"):
            current = (args[0], current[1]) if name == "H" else ((current[0], args[0])
                       if name == "V" else tuple(args))
            points.append(current)
        elif name in ("C", "S"):
            c1 = args[:2] if name == "C" else _reflect(current, cprev, previous, ("C", "S"))
            c2, end = (args[2:4], args[4:6]) if name == "C" else (args[:2], args[2:4])
            points.extend(_cubic(current, c1, c2, end))
            current, cprev = end, c2
        elif name in ("Q", "T"):
            control = args[:2] if name == "Q" else _reflect(current, qprev, previous, ("Q", "T"))
            end = args[2:4] if name == "Q" else args[:2]
            points.extend(_quad(current, control, end))
            current, qprev = end, control
        elif name == "A":
            for cubic in arc_to_cubics(*current, *args):
                points.extend(_cubic(current, cubic[:2], cubic[2:4], cubic[4:6]))
                current = cubic[4:6]
        previous = name
    if points: paths.append((points, False))
    return paths
def _ellipse(cx, cy, rx, ry):
    return [(cx+rx*math.cos(i*math.tau/48), cy+ry*math.sin(i*math.tau/48)) for i in range(48)]
def _geometry(shape):
    tag, data = shape.tag, shape.data
    if tag == "path":
        return _path(data)
    if tag in ("polyline", "polygon"):
        return [(data, tag == "polygon")]
    if tag == "line":
        return [([(data["x1"], data["y1"]), (data["x2"], data["y2"])], False)]
    if tag in ("circle", "ellipse"):
        rx = data.get("r", data.get("rx", 0))
        ry = data.get("r", data.get("ry", 0))
        return [(_ellipse(data["cx"], data["cy"], rx, ry), True)] if rx > 0 and ry > 0 else []
    if tag == "rect":
        x, y, w, h = data["x"], data["y"], data["width"], data["height"]
        if w <= 0 or h <= 0:
            return []
        rx, ry = min(data["rx"], w/2), min(data["ry"], h/2)
        if rx <= 0 or ry <= 0:
            return [([(x,y), (x+w,y), (x+w,y+h), (x,y+h)], True)]
        points = []
        for cx, cy, angle in ((x+w-rx,y+ry,-90), (x+w-rx,y+h-ry,0),
                               (x+rx,y+h-ry,90), (x+rx,y+ry,180)):
            for i in range(5):
                a = math.radians(angle + i*22.5)
                points.append((cx+rx*math.cos(a), cy+ry*math.sin(a)))
        return [(points, True)]
    return []
def _inside(paths, x, y, rule):
    winding = crossings = 0
    for points, _ in paths:
        if len(points) < 3:
            continue
        for i, (x1, y1) in enumerate(points):
            x2, y2 = points[(i+1) % len(points)]
            if (y1 > y) != (y2 > y):
                hit = x1 + (y-y1) * (x2-x1) / (y2-y1)
                if hit > x:
                    crossings += 1
                    winding += 1 if y2 > y1 else -1
    return bool(crossings % 2) if rule == "evenodd" else winding != 0
def _distance(x, y, a, b, radius, cap):
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = dx*dx + dy*dy
    if not length:
        return math.hypot(x-a[0], y-a[1]) <= radius
    t = ((x-a[0])*dx + (y-a[1])*dy) / length
    if t < 0 or t > 1:
        if cap == "butt":
            return False
        if cap == "square":
            extent = radius / math.sqrt(length)
            t = min(1+extent, max(-extent, t))
        else:
            t = min(1, max(0, t))
    return math.hypot(x-a[0]-t*dx, y-a[1]-t*dy) <= radius
def _stroke(paths, x, y, radius, cap):
    for points, closed in paths:
        count = len(points) if closed else len(points)-1
        for i in range(count):
            if _distance(x, y, points[i], points[(i+1) % len(points)], radius, cap):
                return True
    return False
def _blend(out, index, color, coverage):
    if not coverage:
        return
    sa = int(color[3] * coverage + 0.5)
    if not sa:
        return
    da = out.alpha[index]
    denominator = sa*255 + da*(255-sa)
    if not denominator:
        return
    for channel in range(3):
        old = out.rgb[index*3+channel]
        out.rgb[index*3+channel] = int((color[channel]*sa*255 + old*da*(255-sa)) /
                                       denominator + 0.5)
    out.alpha[index] = int((denominator / 255) + 0.5)
def _paint(out, paths, style, scale):
    if not paths:
        return
    points = [p for path, _ in paths for p in path]
    if not points:
        return
    width = max(0.0, _num(style.get("stroke-width", "1"), 1) * scale)
    radius = width / 2
    fill = _color(style.get("fill", "black"), style.get("color", "black"))
    stroke = _color(style.get("stroke", "none"), style.get("color", "black"))
    opacity = min(1.0, max(0.0, _num(style.get("opacity", "1"), 1)))
    fill = (*fill[:3], int(fill[3]*opacity*_num(style.get("fill-opacity", "1"), 1)+0.5))
    stroke = (*stroke[:3], int(stroke[3]*opacity*_num(style.get("stroke-opacity", "1"), 1)+0.5))
    x0 = max(0, int(math.floor(min(p[0] for p in points)-radius)))
    y0 = max(0, int(math.floor(min(p[1] for p in points)-radius)))
    x1 = min(out.width, int(math.ceil(max(p[0] for p in points)+radius)))
    y1 = min(out.height, int(math.ceil(max(p[1] for p in points)+radius)))
    rule = str(style.get("fill-rule", "nonzero")).lower()
    if rule not in ("nonzero", "evenodd"):
        raise ChevronError("invalid_params", detail="Правило заливки SVG: nonzero или evenodd.")
    for y in range(y0, y1):
        for x in range(x0, x1):
            fh = sh = 0
            for dy in (0.25, 0.75):
                for dx in (0.25, 0.75):
                    px, py = x+dx, y+dy
                    fh += bool(fill[3] and _inside(paths, px, py, rule))
                    sh += bool(stroke[3] and radius and _stroke(paths, px, py, radius,
                              style.get("stroke-linecap", "butt")))
            index = y*out.width+x
            _blend(out, index, fill, fh/4)
            _blend(out, index, stroke, sh/4)
def _view(scene, width, height):
    if scene.viewbox:
        x, y, w, h = scene.viewbox
        scale = min(width/w, height/h)
        return scale, scale, (width-w*scale)/2-x*scale, (height-h*scale)/2-y*scale
    return width/scene.width, height/scene.height, 0, 0
def render_scene(scene, width=None, height=None, background=(0, 0, 0, 0)):
    if not isinstance(scene, Scene):
        raise ChevronError("invalid_params", detail="Нужна сцена SVG.")
    if width is None and height is None:
        width, height = math.ceil(scene.width), math.ceil(scene.height)
    elif width is None:
        width = math.ceil(scene.width * height / scene.height)
    elif height is None:
        height = math.ceil(scene.height * width / scene.width)
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ChevronError("invalid_size", detail="Размер SVG должен быть положительным.")
    out = Raster.blank(width, height, background)
    sx, sy, ox, oy = _view(scene, width, height)
    for shape in scene.shapes:
        mapped = []
        for points, closed in _geometry(shape):
            mapped.append(([(apply_transform(shape.transform, x, y)[0]*sx+ox,
                             apply_transform(shape.transform, x, y)[1]*sy+oy)
                            for x, y in points], closed))
        a, b, c, d, _, _ = shape.transform
        scale = math.sqrt((a*a+b*b+c*c+d*d)/2) * (sx+sy)/2
        _paint(out, mapped, shape.style, scale)
    return out
def rasterize_svg(value, width=None, height=None, background=(0, 0, 0, 0), aa=2):
    if aa != 2:
        raise ChevronError("invalid_params", detail="Сглаживание SVG фиксировано: 2×2.")
    if isinstance(width, (tuple, list)) and len(width) == 2:
        width, height = width
    scene = value if isinstance(value, Scene) else parse_svg(value)
    return render_scene(scene, width, height, background)
def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return value if isinstance(value, Raster) else rasterize_svg(value)
render_svg = decode_svg = rasterize_svg
__all__ = ["rasterize_svg", "render_scene", "render_svg", "decode_svg", "run"]
