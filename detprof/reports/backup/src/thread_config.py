"""Общие настройки физики нитей, плотности и направленной тени.

Заявка использует плотность 0.5..2.0. Физический шаг ограничивается
0.6..2.5 толщины нити; настройки по умолчанию сохраняют прежний профиль.
"""
import math
from collections import Counter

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
            if not (0 <= xx < width and 0 <= yy < height) or labels[yy * width + xx] != label:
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
