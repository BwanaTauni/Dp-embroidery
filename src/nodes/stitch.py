"""Одиночный стежок: освещение, волокна и сглаживание краёв."""
from __future__ import annotations

import hashlib
import json
import math

from src.errors import EXIT_OK, ChevronError
import src.nodes.materials as materials
import src.thread_config as config

NODE = "stitch"
STEPS = config.LUT_STEPS
KEYS = ("taper_p", "taper_q", "puncture_k", "ambient", "diffuse", "sheen",
        "spec_exp", "fiber_amp", "stitch_amp", "min_half_px")
DEFAULTS = dict(config.THREAD_DEFAULTS)


def h01(k1, k2):
    """Детерминированное зерно [0, 1) из двух целых ключей (без random)."""
    a = (int(k1) * 73856093) & 0xFFFFFFFF
    b = (int(k2) * 19349663) & 0xFFFFFFFF
    x = (a ^ (b << 13) ^ (b >> 7)) & 0xFFFFFFFF
    x = (x ^ (x >> 15)) * 2246822519 & 0xFFFFFFFF
    x = (x ^ (x >> 13)) * 3266489917 & 0xFFFFFFFF
    x = (x ^ (x >> 16)) & 0xFFFFFFFF
    return ((x >> 8) & 0xFFFFFF) / 16777216.0


def _merge_style(style):
    """Стиль с умолчаниями: все KEYS присутствуют, значения числа."""
    out = dict(DEFAULTS)
    if style is None:
        return out
    if not isinstance(style, dict):
        raise ChevronError("params.style", "стиль должен быть словарём")
    for key, val in style.items():
        if key not in DEFAULTS:
            raise ChevronError("params.style", f"неизвестный параметр {key!r}")
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ChevronError("params.style", f"{key}={val!r} не число")
        out[key] = float(val)
    return out


class Shader:
    """Таблицы стежка (по 257 значений) и вычисление цвета пикселя нити."""

    def __init__(self, style=None, thickness_px=3.0, material=None, silky=False, quality=None):
        self.style = materials.apply(_merge_style(style), material)
        self.material = material
        if quality is not None and quality not in config.QUALITY_PRESETS:
            raise ChevronError("params.range", f"quality={quality!r}")
        self.quality = quality
        self.silky = silky
        if (isinstance(thickness_px, bool)
                or not isinstance(thickness_px, (int, float))
                or not math.isfinite(float(thickness_px))
                or float(thickness_px) <= 0):
            raise ChevronError("params.range", f"толщина {thickness_px!r}")
        self.thickness = float(thickness_px)
        st = self.style
        self.env, self.dip, self.cyl, self.spec = [], [], [], []
        for i in range(STEPS + 1):
            u = -1.0 + 2.0 * i / STEPS
            w = max(0.0, 1.0 - abs(u) ** st["taper_p"]) ** st["taper_q"]
            self.env.append(max(w * self.thickness / 2.0, st["min_half_px"]))
            self.dip.append(1.0 - st["puncture_k"] * u ** 4)
            r = i / STEPS
            h = math.sqrt(max(0.0, 1.0 - r * r))
            self.cyl.append(h)
            self.spec.append(st["sheen"] * (h ** st["spec_exp"]))

    def _offset(self, sample):
        """Стабильное небольшое смещение отдельной нити для плотного застила."""
        v = float(sample[1])
        if self.silky:
            v += (2 * h01(sample[2], sample[3]) - 1) * config.SILK_JITTER
        return v

    def coverage(self, sample):
        """Доля покрытия нити с плавными поперечными и продольными краями."""
        u = max(-1.0, min(1.0, float(sample[0])))
        half = self.env[int(round((u + 1.0) * STEPS / 2.0))]
        if half <= 0:
            return 0
        r = abs(self._offset(sample)) / half
        edge = max(0.0, min(1.0, (1.0 - r) / 0.18))
        tip = max(0.0, min(1.0, (1.0 - abs(u)) / 0.08))
        edge = edge * edge * (3.0 - 2.0 * edge)
        tip = tip * tip * (3.0 - 2.0 * tip)
        return int(round(255 * edge * tip))

    def shade(self, color, sample):
        """Цвет пикселя стежка для образца или None (просвет, нити нет)."""
        if not (isinstance(sample, (tuple, list)) and len(sample) >= 4):
            raise ChevronError("params.invalid", f"образец {sample!r}")
        u, v = float(sample[0]), self._offset(sample)
        k1, k2 = int(sample[2]), int(sample[3])
        extra = float(sample[4]) if len(sample) > 4 else 1.0
        u = max(-1.0, min(1.0, u))
        iu = int(round((u + 1.0) * STEPS / 2.0))
        half = self.env[iu]
        if abs(v) > half or half <= 0.0:
            return None
        r = min(1.0, abs(v) / half)
        ih = min(STEPS, int(round(r * STEPS)))
        h, dip = self.cyl[ih], self.dip[iu]
        st = self.style
        n1, n2 = h01(k1, k2), h01(k2, k1 + 7)
        base = ((st["ambient"] + st["diffuse"] * h) * dip
                * (1.0 + st["fiber_amp"] * (n1 - 0.5))
                * (1.0 + st["stitch_amp"] * (n2 - 0.5)) * extra)
        spec = self.spec[ih] * dip
        if self.silky:
            spec += st["sheen"] * config.SILK_SPECULAR * h * dip
        if self.material == "metallic":
            glint = h01(k1 ^ (iu * 131), k2 ^ (ih * 2017))
            if glint > config.GLINT_THRESHOLD:
                spec += (glint - config.GLINT_THRESHOLD) * config.GLINT_STRENGTH * h
        out = []
        for channel, c in enumerate(_rgb(color)):
            warmth = config.SILK_WARMTH * (1.0 - r) * (1.0 - channel / 2) if self.silky else 0
            val = int(math.floor(c * base + 255.0 * spec + warmth + 0.5))
            out.append(0 if val < 0 else 255 if val > 255 else val)
        return self._optics(tuple(out), u, v, half) if self.quality == "enhanced" else tuple(out)

    def _optics(self, color, u, v, half):
        """Четыре спиральных волокна, ложбинка, блик и рассеянный свет нити."""
        r = max(-1.0, min(1.0, v / half))
        phase = math.pi * (2.0 * r + 2.4 * u)
        strands = 0.5 + 0.5 * math.cos(phase * 4.0)
        valley = 1.0 - config.QUALITY_PRESETS['enhanced']['occlusion'] * abs(r) ** 3
        ribbon = math.exp(-((r - 0.18) / 0.16) ** 2)
        glow = config.QUALITY_PRESETS['enhanced']['glow'] * (1.0 - abs(r))
        return tuple(max(0, min(255, round(c * valley * (0.89 + 0.11 * strands + glow)
                                           + 22 * ribbon))) for c in color)

    def rgba(self, color, sample):
        """Цвет и покрытие: один отсчёт либо четыре подточки края."""
        if self.quality in (None, "fast"):
            px = self.shade(color, sample)
            alpha = (self.coverage(sample) if self.quality is None else 255) if px else 0
            return (px, alpha) if px else (None, 0)
        sums, total = [0, 0, 0], 0
        for du in (-0.025, 0.025):
            for dv in (-0.25, 0.25):
                point = (max(-1.0, min(1.0, float(sample[0]) + du)),
                         float(sample[1]) + dv, *sample[2:])
                px = self.shade(color, point)
                if px is None:
                    continue
                alpha = self.coverage(point)
                total += alpha
                for k in range(3):
                    sums[k] += px[k] * alpha
        if not total:
            return None, 0
        return tuple((value + total // 2) // total for value in sums), (total + 2) // 4


def _rgb(color):
    """Цвет (r, g, b): три целых 0..255 -> кортеж; иначе params.range."""
    ok = (isinstance(color, (tuple, list)) and len(color) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in color))
    if not ok:
        raise ChevronError("params.range", f"цвет {color!r}")
    return (color[0], color[1], color[2])


def run(data):
    """Приём стенда: конверт {"node": "stitch", ...} -> сводка JSON."""
    try:
        obj = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, TypeError, ValueError):
        obj = None
    if not (isinstance(obj, dict) and obj.get("node") == NODE):
        return bytes(data)
    sh = Shader(obj.get("style"), obj.get("thickness_px", 3.0))
    color = _rgb(obj.get("color", [255, 255, 255]))
    samples = obj.get("samples") or []
    if not isinstance(samples, list):
        raise ChevronError("params.invalid", "samples должен быть списком")
    out, hits = [], 0
    for s in samples:
        px = sh.shade(color, s)
        hits += 0 if px is None else 1
        out.append("none" if px is None else "%d,%d,%d" % px)
    summary = {"node": NODE, "hits": hits, "count": len(samples),
               "digest": hashlib.sha256(";".join(out).encode()).hexdigest()}
    return (json.dumps(summary, ensure_ascii=False, sort_keys=True)
            + "\n").encode("utf-8")


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def selftest():
    """Самопроверка: кончики, просвет, объём, блик, зерно, таблицы, отказы."""
    sh = Shader(None, 4.0)
    white, black, gray = (255, 255, 255), (0, 0, 0), (128, 128, 128)
    mid = sh.shade(white, (0.0, 0.0, 1, 2, 1.0))
    edge = sh.shade(white, (0.0, 2.0, 1, 2, 1.0))
    tip = sh.shade(white, (1.0, 0.0, 1, 2, 1.0))
    gap = sh.shade(white, (0.0, 2.01, 1, 2, 1.0))
    half = sh.env[STEPS // 2]
    checks = [
        len(sh.env) == len(sh.dip) == len(sh.cyl) == len(sh.spec) == STEPS + 1,
        half == 2.0 and sh.env[0] == 0.5 and sh.env[-1] == 0.5,
        mid is not None and edge is not None and mid[0] >= edge[0],
        gap is None and sh.shade(white, (0.0, 1.99, 1, 2, 1.0)) is not None,
        tip is not None and tip[0] < mid[0] - 30,
        sh.shade(gray, (0.0, 0.0, 1, 2, 1.0))[0]
        > sh.shade(gray, (0.0, 1.5, 1, 2, 1.0))[0],
        sh.shade(black, (0.0, 0.0, 1, 2, 1.0))[0] >= 40,
        sh.shade(white, (0.0, 0.0, 1, 2, 0.5))[0] < mid[0],
        sh.shade(white, (-2.0, 0.0, 1, 2, 1.0)) == sh.shade(white, (-1.0, 0.0, 1, 2, 1.0)),
        h01(1, 2) == h01(1, 2) and 0.0 <= h01(3, 4) < 1.0 and h01(1, 2) != h01(2, 1),
        Shader({"ambient": 0.9}, 4.0).shade(gray, (0.0, 0.0, 1, 2, 1.0))[0]
        > sh.shade(gray, (0.0, 0.0, 1, 2, 1.0))[0],
        _raises("params.range", lambda: Shader(None, 0.0)),
        _raises("params.style", lambda: Shader({"bad": 1}, 4.0)),
        _raises("params.range", lambda: sh.shade((256, 0, 0), (0, 0, 1, 2))),
    ]
    env = json.dumps({"node": NODE, "thickness_px": 4.0, "color": [255, 255, 255],
                      "samples": [[0.0, 0.0, 1, 2, 1.0], [0.0, 3.0, 1, 2, 1.0]]})
    out = json.loads(run(env.encode("utf-8")).decode("utf-8"))
    checks.append(out["node"] == NODE and out["hits"] == 1 and out["count"] == 2
                  and run(b"x") == b"x")
    ok = sum(1 for c in checks if c)
    print(f"самопроверка stitch: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
