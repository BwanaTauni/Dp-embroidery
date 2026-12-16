"""Одиночный стежок-веретено движка Chevron Stitch Renderer: физика и блик.

Стежок задан локальной координатой u вдоль нити (-1 вход иглы, +1 выход) и
смещением v_px поперёк оси. Профиль веретена: w = (1 - |u|^p)^q, полуширина
half_px = max(w * T / 2, min_half_px). Если |v_px| > half_px — нити нет
(просвет, тёмная дырочка иглы), функция возвращает None.

Цилиндрическая тень: r = min(1, |v_px| / half_px), h = sqrt(1 - r^2).
Прокол сужает яркость к кончикам: dip = 1 - k * u^4. Свет:
    base = (ambient + diffuse * h) * dip * (1 + fiber_amp * (n1 - 0.5))
           * (1 + stitch_amp * (n2 - 0.5)) * extra
    spec = sheen * h^spec_exp * dip
    out  = clamp(round(c * base + 255 * spec), 0, 255)
где n1, n2 — детерминированное целое зерно волокна (k1) и стежка (k2).

Скорость: все степени и корни вынесены в таблицы по 257 значений (ENV —
полуширина, DIP — прокол, CYL — h, SPEC — блик); в цикле пикселя нет pow
и sqrt. Зерно — целочисленный хеш H01(k1, k2) -> [0, 1).

Тесты: selftest() — 12 проверок. Приём стенда: run(data) — конверт
{"node": "stitch", "style": {...}, "thickness_px": T, "color": [r, g, b],
"samples": [[u, v_px, k1, k2, extra], ...]} -> сводка JSON; чужие данные
насквозь.
"""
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

    def __init__(self, style=None, thickness_px=3.0, material=None, silky=False):
        self.style = materials.apply(_merge_style(style), material)
        self.material = material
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
        return tuple(out)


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
