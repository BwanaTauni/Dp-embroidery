"""Общие настройки физики нитей, плотности и направленной тени.

Заявка использует плотность 0.5..2.0. Физический шаг ограничивается
0.6..2.5 толщины нити; настройки по умолчанию сохраняют прежний профиль.
"""
import math
from collections import Counter
from src.physical_config import TEXTURE_PRESETS, THREAD_MATERIALS, merged_physics, physical_shade

QUALITY_ORDER = ('fast', 'detailed', 'enhanced')
QUALITY_PRESETS = {
    'fast': {'samples': 1, 'fibers': 0, 'occlusion': 0.0, 'glow': 0.0},
    'detailed': {'samples': 4, 'fibers': 0, 'occlusion': 0.06, 'glow': 0.0},
    'enhanced': {'samples': 4, 'fibers': 4, 'occlusion': 0.22, 'glow': 0.10},
}
LUT_STEPS = 256
THREAD_DEFAULTS = {
    'taper_p': 2.2, 'taper_q': 0.65, 'puncture_k': 0.35, 'ambient': 0.52,
    'diffuse': 0.48, 'sheen': 0.22, 'spec_exp': 6.0, 'fiber_amp': 0.06,
    'stitch_amp': 0.07, 'min_half_px': 0.5,
}
MATERIAL_PRESETS = {
    'polyester': {},
    'rayon': {'sheen': 1.65, 'spec_exp': 1.6, 'ambient': 1.0,
              'diffuse': 0.95, 'fiber_amp': 0.65, 'puncture_k': 0.9},
    'cotton': {'sheen': 0.18, 'spec_exp': 0.7, 'ambient': 1.08,
               'diffuse': 0.9, 'fiber_amp': 2.4, 'puncture_k': 1.0},
    'metallic': {'sheen': 2.0, 'spec_exp': 2.4, 'ambient': 0.75,
                 'diffuse': 0.85, 'fiber_amp': 0.75, 'puncture_k': 0.85},
}
MATERIAL_LIMITS = {'sheen': 1.0, 'spec_exp': 32.0, 'ambient': 1.5, 'diffuse': 1.5,
                   'fiber_amp': 0.5, 'puncture_k': 1.0}
DENSITY_MIN = 0.5
DENSITY_MAX = 2.0
SPACING_MIN = 0.6
SPACING_MAX = 2.5
DENSE_FACTOR = 0.92
SHORT45_LENGTH = 2.0
SHORT45_SPACING = 0.72
SHORT45_JITTER = 0.65
SHORT45_PUNCTURE = 0.72
TEXTURE_ORDER = tuple(TEXTURE_PRESETS)
PHYSICAL_PRESETS = {name: (p['w_mult'], p['h_scale'], p['spec_pow'], p['spec_gain'],
                           p['twist_amp'], p['ao_floor']) for name, p in TEXTURE_PRESETS.items()}
ORGANIC_LENGTH_JITTER = 0.30
ORGANIC_ANGLE = 1.8
ORGANIC_LIGHT = 0.06
SILK_JITTER = 0.15
SILK_SPECULAR = 0.12
SILK_WARMTH = 4.0
SHADOW_OFFSETS = ((1, 1, 48), (2, 1, 22), (1, 2, 22), (2, 2, 12))
CONTOUR_MIN_PIXELS = 48
CONTOUR_BRIGHTEN = 1.12
CONTOUR_STITCH_LENGTH = 6.0
GLINT_THRESHOLD = 0.975
GLINT_STRENGTH = 12.0

def row_spacing(thickness, density):
    """Шаг рядов в пикселях после ограничения физического множителя."""
    return float(thickness) * max(SPACING_MIN, min(SPACING_MAX, float(density) * DENSE_FACTOR))

def black_lift(sample, rgb, color):
    """Добавить серебристый блик на вершине тёмной цилиндрической нити."""
    luma = .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]
    if luma >= 65:
        return color
    d = max(-1.0, min(1.0, sample.u))
    raw = math.sqrt(max(0.0, 1.0 - d * d))
    lift = min(36.0, (65.0 - luma) * .55) * max(0.0, raw - .78) / .22
    return tuple(min(255, round(c + lift)) for c in color)

def stitch_relief(sample, color, quality):
    """Приподнятая дуга, направленный свет и бороздки между нитями."""
    if not sample.length_px or sample.s_px is None:
        return color
    position = max(0.0, min(1.0, sample.s_px / sample.length_px))
    arch, slope = math.sin(math.pi * position), math.cos(math.pi * position)
    cross = min(1.0, abs(sample.u))
    style = TEXTURE_PRESETS[TEXTURE_ORDER[sample.layer - 1]] if sample.layer else None
    valley = 1.0 - (style['valley'] if style else .32) * cross ** 3
    puncture = 1.0 - .24 / (1.0 + (sample.v_px / .65) ** 2) ** 2
    ridge = .035 * math.cos(math.tau * (sample.s_px / 2.4 + sample.u * 1.5))
    ridge *= style['twist'] if style else 1.0
    if quality == 2:
        ridge += .022 * math.cos(math.tau * (sample.s_px / 1.3 - sample.u * 2.5))
    light = max(.3, min(1.15, (.81 + .22 * arch + .09 * slope + ridge) * valley * puncture))
    return tuple(max(0, min(255, int(c * light + .5))) for c in color)


def graphite_ridge(sample, base, color):
    """Серебристый блик на тёмной нити, не заменяющий её цвет."""
    luma = .2126 * base[0] + .7152 * base[1] + .0722 * base[2]
    if luma >= 60:
        return color
    strength = (60 - luma) / 60
    axis = (sample.u + .20) / .32
    ridge = strength * 42.0 / (1.0 + axis * axis) ** 2
    if sample.s_px is not None:
        ridge *= .90 + .10 * math.cos(math.tau * (sample.s_px / 2.8 + sample.u))
    return tuple(min(255, round(c + ridge * tint))
                 for c, tint in zip(color, (.84, .92, 1.0)))


def _over(out, index, color, alpha):
    """Наложить нить на имеющийся полупрозрачный пиксель."""
    behind = (out.alpha[index] * (255 - alpha) + 127) // 255
    total = alpha + behind
    offset = index * 3
    for k in range(3):
        out.rgb[offset + k] = (color[k] * alpha + out.rgb[offset + k] * behind
                               + total // 2) // total
    out.alpha[index] = total


def contour(out, labels, threads, shader, thread_at):
    """Проложить приподнятую нить вдоль краёв крупных областей."""
    width, height = out.width, out.height
    sizes, cache = Counter(labels), {}
    for index, label in enumerate(labels):
        if label == 255 or sizes[label] < CONTOUR_MIN_PIXELS:
            continue
        y, x = divmod(index, width)
        nx = ny = 0
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            xx, yy = x + dx, y + dy
            if not (0 <= xx < width and 0 <= yy < height) or labels[yy * width + xx] == 255:
                nx, ny = nx + dx, ny + dy
        norm = math.hypot(nx, ny)
        if not norm:
            continue
        along = (-ny * (x + 0.5) + nx * (y + 0.5)) / norm
        u = 2 * ((along / CONTOUR_STITCH_LENGTH) % 1.0) - 1
        color = thread_at(label, threads, cache)
        color = tuple(min(255, int(v * CONTOUR_BRIGHTEN + 0.5)) for v in color)
        sample = (u, 0.0, label * 8191, int(along), 1.0)
        pixel = shader.shade(color, sample)
        alpha = shader.coverage(sample) if pixel else 0
        if alpha:
            _over(out, index, pixel, alpha)


class MacroShader:
    """Соединяет прежние образцы с калиброванной макронитью."""

    def __init__(self, style, thickness, material, quality):
        from src.nodes.stitch_macro import StitchKernel, _BASE, _PRESETS
        settings = dict(_BASE)
        settings.update(_PRESETS.get(material, {}))
        if style:
            settings['gloss'] *= style.get('sheen', .22) / .22
            settings['puncture_k'] *= style.get('puncture_k', .35) / .35
        class FiberKernel(StitchKernel):
            def shade(self, sample, rgb):
                color = super().shade(sample, rgb)
                if color is None or self._q != 2 or not sample.layer or not self.fuzz:
                    return color
                phase = (sample.s_px or 0.0)*5.3 + sample.u*19.7
                gain = 1.0 + self.fuzz*.10*math.sin(phase)
                return tuple(max(0, min(255, round(c*gain))) for c in color)
        self.kernel = FiberKernel(settings, width=thickness, quality=quality)
        self.quality, self.thickness = quality, thickness
        self.material = material or 'polyester'
        self.kernel.material = self.material
        self.base_fuzz = self.kernel.fuzz

    def _sample(self, source, across=0.0, along=0.0):
        """Преобразовать вдоль/поперёк в координаты калиброванного ядра."""
        from src.nodes.stitch_macro import Sample
        u, v, k1, k2 = source[:4]
        length = getattr(source, 'length_px', 16.0)
        position = getattr(source, 's_px', (u + 1) * length / 2) + along
        axial = min(position, length - position)
        preset = getattr(source, 'preset', None) or getattr(source, 'lighting', None)
        width = self.thickness * merged_physics(preset, self.material)['w_mult'] if preset else (
            self.thickness)
        width *= getattr(source, 'width_scale', 1.0)
        sample = Sample((v + across) * 2 / width, max(0.0, axial), k1, k2,
                        taper_bias=getattr(source, 'taper_bias', 0.0))
        sample.s_px, sample.length_px = position, length
        sample.axial, sample.width_px = axial, width
        sample.layer = TEXTURE_ORDER.index(preset) + 1 if preset in TEXTURE_PRESETS else 0
        return sample

    def rgba(self, color, source):
        """Адаптивно сгладить край и прокол четырьмя подточками."""
        self.kernel.fill_mode = ('satin' if getattr(source, 'lighting', None) and not
                                 getattr(source, 'preset', None) else 'tatami')
        angle = getattr(source, 'angle', None)
        if angle is not None:
            self.kernel.angle = angle
        sample = self._sample(source)
        preset = TEXTURE_ORDER[sample.layer - 1] if sample.layer else None
        packing = {'silky': .82, 'plush': .85, 'heavy': .91, 'macro_relief': .88}
        gap = .55 if self.kernel.fill_mode == 'satin' else packing.get(preset, .72)
        self.kernel.row_gap_px = getattr(source, 'row_gap_px', None) or self.thickness*gap
        self.kernel.fuzz = (merged_physics(preset, self.material)['fuzz']
                            if preset else self.base_fuzz)
        near_edge = abs(sample.u) >= 0.65 or sample.axial < 2.0
        offsets = ((-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25))
        offsets = offsets if self.quality == 'enhanced' and (near_edge or sample.layer) else (
            (0.0, 0.0),)
        sums, total = [0, 0, 0], 0.0
        angle = getattr(source, 'angle', None) or 0.0
        ca, sa = math.cos(angle), math.sin(angle)
        for dx, dy in offsets:
            sample = self._sample(source, -sa * dx + ca * dy, ca * dx + sa * dy)
            px = self.kernel.shade(sample, color)
            if px is None:
                continue
            alpha = sample.alpha
            total += alpha
            for k in range(3):
                sums[k] += px[k] * alpha
        if total <= 0:
            return None, 0
        brightness = getattr(source, 'extra', 1.0)
        return (tuple(max(0, min(255, round(value / total * brightness))) for value in sums),
                round(255 * total / len(offsets)))

    def shade(self, color, source):
        return self.rgba(color, source)[0]

    def coverage(self, source):
        return self.rgba((255, 255, 255), source)[1]


def choose_shader(style, thickness, material, quality, shader_style, classic, silky):
    """Fast и classic сохраняют прежний шейдер; остальные режимы — макронить."""
    if shader_style not in ('classic', 'macro'):
        raise ValueError('неизвестный стиль нити')
    if quality in ('detailed', 'enhanced') and shader_style == 'macro':
        return MacroShader(style, thickness, material, quality)
    return classic(style, thickness, material, silky=silky and quality != 'fast', quality=quality)


def contact_shadow(out, labels):
    """Контактная тень у границ соседних меток; порядок слоёв оценивается по меткам."""
    w, h = out.width, out.height
    for y in range(h):
        for x in range(w):
            i = y * w + x
            if labels[i] == 255 or out.alpha is not None and not out.alpha[i]:
                continue
            neighbors = ((x - 1, y), (x, y - 1))
            if not any(0 <= xx < w and 0 <= yy < h and labels[yy * w + xx] != 255
                       and labels[yy * w + xx] != labels[i] for xx, yy in neighbors):
                continue
            j = 3 * i
            for k in range(3):
                out.rgb[j + k] = int(out.rgb[j + k] * 0.84 + 0.5)
