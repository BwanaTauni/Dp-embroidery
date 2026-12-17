"""Калиброванные параметры высоты, материалов и освещения нити."""
import math
from functools import lru_cache

TEXTURE_PRESETS = {
    'silky': dict(w_mult=1.00, spec_pow=56, spec_gain=.55, twist_amp=.05,
                  twist_pitch_px=18.0, ao_floor=.82, h_scale=1.00, fuzz=.00,
                  puncture_k=.25, length=5.3, puncture=.25, valley=.22, twist=.65, seam=.92),
    'plush': dict(w_mult=1.08, spec_pow=28, spec_gain=.38, twist_amp=.07,
                  twist_pitch_px=20.0, ao_floor=.70, h_scale=1.35, fuzz=.03,
                  puncture_k=.20, length=4.8, puncture=.20, valley=.55, twist=1.0, seam=.82),
    'heavy': dict(w_mult=1.25, spec_pow=10, spec_gain=.14, twist_amp=.11,
                  twist_pitch_px=14.0, ao_floor=.78, h_scale=1.10, fuzz=.12,
                  puncture_k=.30, length=4.2, puncture=.30, valley=.44, twist=1.8, seam=.72),
    'macro_relief': dict(w_mult=1.00, spec_pow=72, spec_gain=.68, twist_amp=.04,
                         twist_pitch_px=16.0, ao_floor=.75, h_scale=1.15, fuzz=.00,
                         puncture_k=.75, length=5.0, puncture=.75, valley=.48, twist=1.25,
                         seam=.65),
}
THREAD_MATERIALS = {
    'polyester': dict(spec_gain_mult=1.00, spec_pow_mult=1.00, twist_amp_mult=1.00,
                      fuzz_add=.00, w_mult=1.00),
    'rayon': dict(spec_gain_mult=1.25, spec_pow_mult=1.15, twist_amp_mult=.80,
                  fuzz_add=.00, w_mult=.97),
    'cotton': dict(spec_gain_mult=.45, spec_pow_mult=.55, twist_amp_mult=1.30,
                   fuzz_add=.08, w_mult=1.05),
    'metallic': dict(spec_gain_mult=1.60, spec_pow_mult=1.80, twist_amp_mult=.50,
                     fuzz_add=.00, w_mult=.92),
}


SINE_TABLE = tuple(math.sin(math.tau * i / 1024) for i in range(1024))
HALF_VECTOR = math.sqrt(.4 ** 2 + .6 ** 2 + 1.7 ** 2)
HEIGHT_TABLE = tuple(math.sqrt(max(0.0, 1.0 - (i / 255) ** 2)) for i in range(256))


def sine_lut(angle):
    """Синус с линейной интерполяцией таблицы из 1024 значений."""
    position = angle * (1024 / math.tau)
    whole = math.floor(position)
    fraction = position - whole
    a, b = SINE_TABLE[whole & 1023], SINE_TABLE[(whole + 1) & 1023]
    return a + (b - a) * fraction


@lru_cache(maxsize=32)
def spec_table(power):
    """Таблица блика на 256 значений нормализованного скалярного произведения."""
    return tuple((i / 255) ** power for i in range(256))


def lookup(table, x):
    """Линейная интерполяция по таблице нормализованных значений."""
    pos = max(0.0, min(1.0, x)) * 255
    index = min(254, int(pos))
    part = pos - index
    return table[index] + (table[index + 1] - table[index]) * part


@lru_cache(maxsize=128)
def light_angle(angle):
    """Направления света при неизменном угле вышивки."""
    return sine_lut(angle), math.cos(angle)


@lru_cache(maxsize=16)
def merged_physics(preset, material):
    """Сочетать фактуру и материал с заданными ограничениями."""
    p = TEXTURE_PRESETS[preset]
    m = THREAD_MATERIALS.get(material, THREAD_MATERIALS['polyester'])
    result = dict(p)
    result['spec_pow'] = min(120, p['spec_pow'] * m['spec_pow_mult'])
    result['spec_gain'] = min(.95, p['spec_gain'] * m['spec_gain_mult'])
    result['twist_amp'] = p['twist_amp'] * m['twist_amp_mult']
    result['fuzz'] = min(.20, p['fuzz'] + m['fuzz_add'])
    result['w_mult'] = p['w_mult'] * m['w_mult']
    return result


def capsule_height(d, position, length, settings):
    """Высота закруглённой нити с погружением в точках прокола."""
    h = math.sqrt(max(0.0, 1.0 - d * d))
    t = max(0.0, min(1.0, position / length)) if length > 0 else .5
    taper = max(0.0, 1.0 - min(t, 1.0 - t) / .10)
    return h * (1.0 - settings['puncture_k'] * taper * .6) * settings['h_scale']


def stitch_profile(raw, d, pos, length, width, p, mode):
    """Высота, освещённость и тень для глади или татами в пикселях."""
    width = max(.05, width)
    t = max(0.0, min(1.0, pos / length)) if length > 0 else .5
    taper_px = min(1.5, .15 * length)
    taper = max(0.0, 1.0 - min(t * length, (1.0 - t) * length) / taper_px) if taper_px else 0
    effective = p['puncture_k'] * max(0.0, min(1.0, (length - 3.3 * width) / (2 * width)))
    height = raw * (1.0 - effective * taper * .6)
    floor = max(p['ao_floor'], .88) if mode == 'satin' else p['ao_floor']
    if mode == 'tatami':
        floor = {'plush': .62, 'macro_relief': .62, 'heavy': .68, 'silky': .78}[p['name']]
    ao = floor + (1.0 - floor) * math.exp(-((abs(d) - .9) * 4.0) ** 2)
    ao *= 1.0 - .15 * effective * taper
    diffuse = .38 + .62 * height ** 1.2 if mode == 'tatami' else .52 + .48 * height
    groove = 1.0 - .28 * math.exp(-(((abs(d) - .92) * 6.0) ** 2))
    return diffuse * ao * (groove if mode == 'tatami' else 1.0)


def physical_shade(sample, rgb, kernel):
    """Мировой полувектор, цилиндрический профиль и блик на чёрной нити."""
    from src.thread_config import TEXTURE_ORDER
    p = merged_physics(TEXTURE_ORDER[sample.layer - 1], getattr(kernel, 'material', 'polyester'))
    d = max(-1.0, min(1.0, sample.u))
    raw = lookup(HEIGHT_TABLE, abs(d)) if abs(d) < .98 else math.sqrt(max(0.0, 1.0-d*d))
    sa, ca = light_angle(kernel.angle)
    nx, ny, nz = -sa * d, ca * d, raw * p['h_scale']
    norm = math.sqrt(nx * nx + ny * ny + nz * nz)
    half = HALF_VECTOR
    dot = max(0.0, min(1.0, (nx * -.4 + ny * -.6 + nz * 1.7) / (norm * half))) if norm else 0.0
    spec = lookup(spec_table(p['spec_pow']), dot) * p['spec_gain']
    pos = sample.s_px if sample.s_px is not None else 0.0
    twist = 1.0 + p['twist_amp'] * math.sin(math.tau * (pos / p['twist_pitch_px'] + d * .25))
    mode = getattr(kernel, 'fill_mode', None)
    if mode in ('satin', 'tatami'):
        settings = dict(p, name=TEXTURE_ORDER[sample.layer - 1])
        diffuse = stitch_profile(raw, d, pos, sample.length_px or 0.0,
                                 sample.width_px or kernel.width, settings, mode) * twist
    else:
        floor = p['ao_floor']
        ao = floor + (1.0 - floor) * math.exp(-((abs(d) - .9) * 4.0) ** 2)
        height = capsule_height(d, pos, sample.length_px or 0.0, p) / p['h_scale']
        diffuse = (.52 + .48 * height) * twist * ao
    luma = .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]
    silver = min(28.0, max(0.0, 60.0 - luma) * .45) * max(0.0, raw - .65) / .35
    return tuple(max(0, min(255, round(c * diffuse + 255 * spec + silver * tint)))
                 for c, tint in zip(rgb, (.90, .92, 1.00)))
