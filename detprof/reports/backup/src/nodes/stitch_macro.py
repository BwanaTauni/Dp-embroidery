"""Procedural machine-embroidery stitch engine."""
from __future__ import annotations
from functools import lru_cache
from math import cos, pi, sin, sqrt
__all__ = ["Sample", "StitchKernel"]; TAU = 2.0 * pi  # noqa: E702
_Q = {"fast": 0, "detailed": 1, "enhanced": 2}; _MASK = (1 << 64) - 1
_BASE = {"twist": 1.0, "gloss": 1.0, "occlusion": 1.0, "fuzz": 1.0,
         "puncture_k": 1.0, "ply_k": 1.0, "overlap_k": 1.0}
_PRESETS = {
    "cotton": {"twist": .85, "gloss": .45, "occlusion": 1.1, "fuzz": 1.3,
              "puncture_k": 1.1, "ply_k": .8},
    "rayon": {"twist": 1.05, "gloss": 1.25, "occlusion": 1.0, "fuzz": .75,
              "puncture_k": 1.2, "ply_k": 1.15},
    "silk": {"twist": 1.15, "gloss": 1.45, "occlusion": .9, "fuzz": .55,
              "puncture_k": 1.3, "ply_k": 1.25},
    "metallic": {"twist": .7, "gloss": 1.8, "occlusion": .8, "fuzz": .35,
              "puncture_k": 1.0, "ply_k": .7},
}
_SUB2 = tuple((dx, dy) for dy in (-.25, .25) for dx in (-.25, .25))
def _clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x
def _byte(x):
    return 0 if x <= 0 else 255 if x >= 255 else int(x + .5)
def _smooth(a, b, x):
    t = _clamp((x - a) / (b - a)); return t * t * (3.0 - 2.0 * t)  # noqa: E702
def _bell(x): y = 1.0 + x * x; return 1.0 / (y * y)  # noqa: E702
def _end_jitter(k1, k2, far):
    z = (int(k1) * 0x9E3779B97F4A7C15 ^ int(k2) * 0xBF58476D1CE4E5B9
         ^ (0xD1B54A32D192ED03 if far else 0x94D049BB133111EB)) & _MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
    z ^= z >> 31
    return (-1.0 if z & 1 else 1.0) * (.4 + .45 * ((z >> 40) / 16777216.0))
@lru_cache(maxsize=8192)
def _variation(k1, k2):
    state = (int(k1) * 0x9E3779B97F4A7C15 + int(k2) * 0xBF58476D1CE4E5B9
             + 0x94D049BB133111EB) & _MASK
    def rnd():
        nonlocal state
        state = (state + 0x9E3779B97F4A7C15) & _MASK
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return ((z ^ (z >> 31)) >> 40) / 16777216.0
    phase, bright = TAU * rnd(), .985 + .030 * rnd()
    twist, gloss = .92 + .16 * rnd(), .82 + .36 * rnd()
    hue, spec, grain = (rnd() - .5) * .030, (rnd() - .5) * .05, rnd()
    tint = (1.0 + hue, 1.0 - .15 * hue, 1.0 - .85 * hue)
    return phase, bright, twist, gloss, tint, spec, grain
class Sample:
    __slots__ = ("u", "v_px", "k1", "k2", "extra", "taper_bias", "alpha", "edge_alpha",
                 "s_px", "axial", "length_px", "cone", "var", "width_px", "overlap", "layer")
    def __init__(self, u: float, v_px: float, k1: int, k2: int,
                 extra: float = 1.0, taper_bias: float = 0.0):
        self.u = float(u)
        self.v_px = max(0.0, float(v_px))
        self.k1, self.k2 = int(k1), int(k2)
        self.extra = float(extra)
        self.taper_bias = _clamp(float(taper_bias), -0.4, 0.4)
        self.alpha = self.edge_alpha = 0.0
        self.s_px = self.axial = self.length_px = self.var = None
        self.cone = 1.0
        self.width_px = None       # exact full thread width in output pixels
        self.overlap = 0.0         # contact shadow cast by a higher layer
        self.layer = 0
class StitchKernel:
    __slots__ = ("quality", "_q", "angle", "width", "twist", "gloss",
                 "occlusion", "fuzz", "puncture_k", "ply_k", "overlap_k",
                 "_lu", "_lz", "_spec_u", "short_45", "material", "fill_mode")
    def __init__(self, style=None, angle: float = 0.0, width: float = 1.0,
                 quality: str = "enhanced") -> None:
        if quality not in _Q:
            raise ValueError("quality must be fast, detailed, or enhanced")
        self.quality, self._q = quality, _Q[quality]
        self.short_45, self.material, self.fill_mode = False, 'polyester', None
        self.angle, self.width = float(angle), max(.05, float(width))
        cfg = dict(_BASE)
        if isinstance(style, str):
            cfg.update(_PRESETS.get(style.lower(), {}))
        elif style is not None:
            get = getattr(style, "get", None)
            for key in cfg:
                val = get(key) if get else getattr(style, key, None)
                if val is not None:
                    cfg[key] = float(val)
        self.twist, self.gloss = cfg["twist"], cfg["gloss"]
        self.occlusion, self.fuzz = cfg["occlusion"], cfg["fuzz"]
        self.puncture_k = max(0.0, cfg["puncture_k"])
        self.ply_k, self.overlap_k = max(0.0, cfg["ply_k"]), max(0.0, cfg["overlap_k"])
        ca, sa = cos(self.angle), sin(self.angle)
        self._lu = _clamp(-.48 * ca + .22 * sa, -.80, .80)
        self._lz = sqrt(max(.05, 1.0 - self._lu * self._lu))
        self._spec_u = _clamp(-.32 * ca + .20 * sa, -.58, .58)
    def _cone(self, s):
        if self.fill_mode == "satin" and s.length_px and s.length_px < 3.3 * self.width:
            return 1.0
        if self.short_45:
            return min(1.0, .85 + .15 * s.v_px / 2.0)
        if s.v_px >= 4.0:
            return 1.0
        near = 1.0 - s.v_px / 4.0
        cone = .22 + .78 * s.v_px / 4.0
        side = 1.0
        if s.length_px and s.s_px is not None:
            side = 1.0 if s.s_px < .5 * s.length_px else -1.0
        return _clamp(cone * (1.0 - side * s.taper_bias * near), .12, 1.12)
    def _foot(self, sample, extra=None):
        if isinstance(sample, Sample):
            width_px = sample.width_px or self.width
            foot = 2.0 / max(.05, width_px)
        else:
            foot = 1.0 if extra is None else extra
        return _clamp(abs(foot), .004, 4.0)
    def edge_alpha(self, sample, extra=None) -> float:
        if isinstance(sample, Sample):
            u, v = sample.u, sample.v_px
            sample.cone = self._cone(sample)
            u /= sample.cone
            foot = self._foot(sample, extra)
            phase = 0.0
            if self._q == 2:
                if sample.var is None:
                    sample.var = _variation(sample.k1, sample.k2)
                phase = sample.var[0]
        else:
            u, v = float(sample), 0.0
            foot = self._foot(sample, extra)
            phase = 0.0
        e = .5 * foot
        d = 1.0 - abs(u)
        if d >= 0.0:
            return 1.0
        if d <= -e:
            return 0.0
        if self._q == 0:
            return 1.0 + d / e
        if self._q == 1:
            return .25 * sum(_clamp(1.0 + (d + dx * foot) / e)
                            for dx, _ in _SUB2)
        j = self.fuzz * (.06 * sin(v * 3.7 + phase)
                          + .03 * sin(v * 8.3 + phase * 1.7)) * e
        return _smooth(-e, 0.0, d + j)
    def coverage(self, sample) -> float:
        cross = self.edge_alpha(sample)
        short_satin = (self.fill_mode == "satin" and sample.length_px
                       and sample.length_px < 3.3 * self.width)
        ax = None if self.short_45 or short_satin else sample.axial
        if ax is not None and ax < 1.5 and sample.length_px and sample.s_px is not None:
            ax += _end_jitter(sample.k1, sample.k2, sample.s_px >= .5 * sample.length_px)
        end = 1.0 if ax is None or ax >= .65 else _smooth(-.65, .65, ax)
        alpha = _clamp(cross * end)
        sample.edge_alpha, sample.alpha = cross, alpha
        return alpha
    def _fast(self, sample, rgb_tuple):
        r, g, b = rgb_tuple
        if self._q == 0:  # direct, sharp cylinder; no supersampling or ply math
            sample.cone = 1.0 if sample.v_px >= 4.0 else self._cone(sample)
            u = sample.u / sample.cone
            au = abs(u)
            foot = 2.0 / max(.05, sample.width_px or self.width)
            foot = .004 if foot < .004 else 4.0 if foot > 4.0 else foot
            e = .5 * foot
            a = 1.0 if au <= 1.0 else 0.0 if au >= 1.0 + e else 1.0 - (au - 1.0) / e
            ax = None if self.short_45 else sample.axial
            if ax is not None and ax < 1.5 and sample.length_px and sample.s_px is not None:
                ax += _end_jitter(sample.k1, sample.k2, sample.s_px >= .5 * sample.length_px)
            if ax is not None and ax < .65:
                t = (ax + .65) * .7692307692
                a *= 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
            sample.edge_alpha = sample.alpha = a
            if a <= .002:
                return None
            z = sqrt(max(0.0, 1.0 - min(1.0, au) ** 2))
            diffuse = .48 + .52 * max(0.0, u * self._lu + z * self._lz)
            if sample.v_px < 3.5:
                diffuse *= 1.0 - .68 * self.puncture_k * _bell(sample.v_px / 1.8)
            lum = diffuse
            ri, gi, bi = int(r * lum + .5), int(g * lum + .5), int(b * lum + .5)
            return (0 if ri < 0 else 255 if ri > 255 else ri,
                    0 if gi < 0 else 255 if gi > 255 else gi,
                    0 if bi < 0 else 255 if bi > 255 else bi)
    def shade(self, sample, rgb_tuple) -> tuple[int, int, int] | None:
        if self._q == 0:
            return self._fast(sample, rgb_tuple)
        if self.coverage(sample) <= .002:
            return None
        if sample.layer:
            from src.thread_config import physical_shade, black_lift
            return black_lift(sample, rgb_tuple, physical_shade(sample, rgb_tuple, self))
        return self._shade_fine(sample, rgb_tuple)
    def _shade_fine(self, sample, rgb_tuple):
        r, g, b = rgb_tuple
        u = _clamp(sample.u / sample.cone, -1.15, 1.15)
        v, au = sample.v_px, abs(u)
        if self._q == 1:
            phase, bright, twist, gloss = 0.0, 1.0, 1.0, 1.0
            tint, spec_off, grain = (1.0, 1.0, 1.0), 0.0, 0.0
        else:
            var = sample.var or _variation(sample.k1, sample.k2)
            phase, bright, twist, gloss, tint, spec_off, grain = var
        z = sqrt(max(0.0, 1.0 - min(1.0, au) ** 2))
        puncture = 1.0 - .70 * self.puncture_k * _bell(v / 1.8) if v < 4.0 else 1.0
        ao = puncture  # cross-layer shadows are composited onto the underlay
        diffuse = .46 + .54 * max(0.0, u * self._lu + z * self._lz)
        if self._q == 1:
            spec = .16 * _bell((u - self._spec_u) / .34)
            lum = diffuse * ao
        else:
            sp = v if sample.s_px is None else sample.s_px
            wpx = sample.width_px or self.width
            wave = TAU * (sp / max(1.0, .28 * wpx) + .48 * u * self.twist) + phase
            fiber = self.ply_k * (.018 * cos(wave) + .006 * cos(2.0 * wave + phase))
            center = self._spec_u + spec_off + .006 * cos(wave)
            spec = gloss * (.22 * _bell((u - center) / .34)
                            + .025 * self.ply_k * (.5 + .5 * cos(wave))
                            * _bell((u - center) / .17))
            lum = (diffuse + fiber) * ao
        lum *= bright
        tr, tg, tb = tint
        white, sheen = 255.0 * spec, .34 if self._q == 1 else .46
        color = (_byte(r * lum * tr + white * sheen),
                 _byte(g * lum * tg + white * (sheen - .03)),
                 _byte(b * lum * tb + white * (sheen - .08)))
        if self.short_45 or sample.layer:
            from src.thread_config import stitch_relief, graphite_ridge
            color = graphite_ridge(sample, rgb_tuple, stitch_relief(sample, color, self._q))
        return color
def height_contact(out, active, heights):
    """Тень соседней нити по буферу высот после обоих проходов."""
    w, h = out.width, out.height
    for i in set(active):
        y, x = divmod(i, w)
        if x + 2 >= w or y + 2 >= h or heights[i] <= 0: continue
        height, neighbor = heights[i], heights[i + 2 * w + 2]
        if neighbor > 1.15 * height:
            shadow = .82 + .18 * height / (neighbor + 1e-6)
            for k in range(3): out.rgb[3*i+k] = round(out.rgb[3*i+k] * shadow)
def configure_short(shader, layout, puncture):
    if layout.get('fill_mode') != 'short_45':
        return
    if hasattr(shader, 'kernel'):
        shader.kernel.short_45 = True
        shader.kernel.puncture_k = puncture
    else:
        puncture = puncture if shader.quality in ('detailed', 'enhanced') else .25
        shader.style['puncture_k'] = puncture
        n = len(shader.dip) - 1
        shader.dip = [1.0 - puncture * (-1.0 + 2.0 * i / n) ** 4 for i in range(n + 1)]
def run(value):
    return bytes(value)
