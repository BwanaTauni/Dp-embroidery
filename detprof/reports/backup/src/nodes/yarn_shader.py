"""Освещение цилиндрической нити в плоскости поперечного сечения."""
import math


def smooth(lo, hi, value):
    """Гладкий переход от нуля к единице на заданном диапазоне."""
    t = max(0.0, min(1.0, (value-lo)/(hi-lo)))
    return t*t*(3.0-2.0*t)


def section(sample, kernel, settings):
    """Отдельно видимая ширина ряда и физическая ширина нити."""
    d = max(-1.0, min(1.0, sample.u))
    width = sample.width_px or kernel.width
    row_gap = kernel.width * (.55 if kernel.fill_mode == 'satin' else .72)
    v = abs(d) * width * .5
    q = min(1.0, v / max(.5, .5 * row_gap))
    raw = math.sqrt(max(0.0, 1.0-d*d))
    ao = 1.0 - (1.0-settings['ao_floor']) * smooth(.54, 1.0, q)
    valley = 1.0 - settings['valley'] * smooth(.76, 1.0, q)
    return d, raw, ao * valley


def optics(d, z, sample, kernel, p):
    """Нормаль эллиптической нити и блик в поперечной плоскости."""
    sa, ca = math.sin(kernel.angle), math.cos(kernel.angle)
    position = sample.s_px if sample.s_px is not None else 0.0
    phase = math.tau * (position / p['twist_pitch_px'] + d*.25)
    wave = math.sin(phase)
    nu, nz = d*p['h_scale'] + p['twist_amp'] * .12 * wave, z
    norm = math.hypot(nu, nz)
    if not norm:
        return 0.0, 0.0, wave
    nu, nz = nu/norm, nz/norm
    light_u, light_z = .46*sa-.58*ca, .82
    light_norm = math.hypot(light_u, light_z)
    diffuse = max(0.0, (nu*light_u+nz*light_z)/light_norm)
    half_u, half_z = .4*sa-.6*ca+.025*wave, 1.7
    half_norm = math.hypot(half_u, half_z)
    dot = max(0.0, min(1.0, (nu*half_u+nz*half_z)/half_norm))
    axis = .4*ca+.6*sa
    spec = dot ** p['spec_pow'] * p['spec_gain'] * (1.0-.30*axis*axis)
    return diffuse, spec, wave


def shade(sample, rgb, kernel, p):
    """Матовая основа, окрашенный блик и единственное осветление чёрной нити."""
    d, z, occlusion = section(sample, kernel, p)
    diffuse, spec, wave = optics(d, z, sample, kernel, p)
    material = kernel.material
    metallic = 1.0 if material == 'metallic' else 0.0
    fiber = 1.0 + (.06 * wave if material == 'cotton' else .015 * wave)
    glint = (1.0 + .22 * max(0.0, wave)) if metallic else 1.0
    luma = .2126*rgb[0] + .7152*rgb[1] + .0722*rgb[2]
    dark = max(0.0, min(1.0, (65.0-luma)/65.0))
    crown_lift = 9.0 * dark * z ** 3
    brightness = (.42 + .58*diffuse) * occlusion * fiber
    reflection = max(0.0, min(.78, spec * glint))
    output = []
    for channel in rgb:
        base = max(0.0, min(1.0, channel * brightness / 255.0))
        tint = (1.0-metallic) + metallic * channel / 255.0
        value = base + (1.0-base) * reflection * tint
        output.append(max(0, min(255, round(value*255.0+crown_lift))))
    return tuple(output)


def run(value):
    """Пропуск для проверки последовательности узлов."""
    return bytes(value)
