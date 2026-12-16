"""Общие настройки физики нитей, плотности и направленной тени.

Заявка использует плотность 0.5..2.0. Физический шаг ограничивается
0.6..2.5 толщины нити; настройки по умолчанию сохраняют прежний профиль.
"""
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
SHADOW_OFFSETS = ((1, 1, 48), (2, 1, 22), (1, 2, 22), (2, 2, 12))
GLINT_THRESHOLD = 0.975
GLINT_STRENGTH = 12.0


def row_spacing(thickness, density):
    """Шаг рядов в пикселях после ограничения физического множителя."""
    return float(thickness) * max(SPACING_MIN, min(SPACING_MAX, float(density)))
