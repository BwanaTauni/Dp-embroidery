"""Освещение цилиндрической нити в плоскости поперечного сечения.

Перенастройка DFE3: тоньше нить, мягче межнитевые борозды, площе
«колбасные» купола и добавлен анизотропный блик Kajiya–Kay — бегущая
шёлковая полоса света вдоль всего пучка параллельных нитей плюс лёгкие
ямки прокола иглы на концах стежка.
"""
import math
from src.physical_config import capsule_height, kajiya_sheen, needle_dimple


def smooth(lo, hi, value):
    """Гладкий переход от нуля к единице на заданном диапазоне."""
    t = max(0.0, min(1.0, (value-lo)/(hi-lo)))
    return t*t*(3.0-2.0*t)


def section(sample, kernel, settings):
    """Отдельно видимая ширина ряда и физическая ширина нити."""
    d = max(-1.0, min(1.0, sample.u))
    width = sample.width_px or kernel.width
    row_gap = getattr(sample, 'row_gap_px', None) or getattr(kernel, 'row_gap_px', None)
    row_gap = row_gap or kernel.width * (.55 if kernel.fill_mode == 'satin' else .72)
    v = abs(d) * width * .5
    q = min(1.0, v / max(.5, .5 * row_gap))
    raw = math.sqrt(max(0.0, 1.0-d*d))
    ao = 1.0 - (1.0-settings['ao_floor']) * smooth(.82, 1.0, q)
    # мягкая борозда: затемнение между рядами, без чёрных «канав»
    valley = 1.0 - settings['valley'] * smooth(.86, 1.0, q)
    return d, raw, ao * valley


def surface(sample, kernel, p):
    """Высота и нормаль одного профиля с закруглением и погружением концов."""
    d = max(-1.0, min(1.0, sample.u))
    width = sample.width_px or kernel.width
    length = sample.length_px or width * 6.0
    pos = sample.s_px if sample.s_px is not None else length * .5
    settings = dict(p, width_px=width)

    def height(u, x):
        return capsule_height(max(-1.0, min(1.0, u)), x, length, settings)
    h = height(d, pos)
    step = .02
    # плоский купол: меньше выпуклости у торцов стежка
    du = (height(d+step, pos)-height(d-step, pos)) / (step*width) * 0.55
    ds = (height(d, pos+step)-height(d, pos-step)) / (2*step)
    return h, -du, -ds


def optics(d, z, sample, kernel, p):
    """Нормаль поверхности и анизотропный блик относительно оси нити."""
    sa, ca = math.sin(kernel.angle), math.cos(kernel.angle)
    position = sample.s_px if sample.s_px is not None else 0.0
    phase = math.tau * (position / p['twist_pitch_px'] + d*.25)
    wave = math.sin(phase)
    height, nu, ns = surface(sample, kernel, p)
    nu += p['twist_amp'] * .10 * wave
    norm = math.sqrt(nu*nu+ns*ns+1.0)
    nu, ns, nz = nu/norm, ns/norm, 1.0/norm
    light_u, light_s, light_z = .46*sa-.58*ca, .46*ca+.58*sa, .82
    light_norm = math.sqrt(light_u**2+light_s**2+light_z**2)
    diffuse = max(0.0, (nu*light_u+ns*light_s+nz*light_z)/light_norm)
    half_norm = math.sqrt(light_u**2+light_s**2+(light_z+1.0)**2)
    dot = max(0.0, (nu*light_u+ns*light_s+nz*(light_z+1.0))/half_norm)
    spec = dot ** p['spec_pow'] * p['spec_gain'] * (1.0-.30*light_s*light_s)
    return diffuse, spec, wave


def position_noise(sample):
    """Воспроизводимая мелкая фактура нити."""
    return (sample.s_px or 0.0) * 5.3 + sample.u * 19.7


def shade(sample, rgb, kernel, p):
    """Матовая основа, окрашенный блик и единственное осветление чёрной нити."""
    d, z, occlusion = section(sample, kernel, p)
    diffuse, spec, wave = optics(d, z, sample, kernel, p)
    material = kernel.material
    metallic = 1.0 if material == 'metallic' else 0.0
    fuzz = p['fuzz'] * math.sin(position_noise(sample))
    fiber = 1.0 + (.06 * wave if material == 'cotton' else .015 * wave) + fuzz * .14
    glint = (1.0 + .22 * max(0.0, wave)) if metallic else 1.0
    luma = .2126*rgb[0] + .7152*rgb[1] + .0722*rgb[2]
    dark = max(0.0, min(1.0, (65.0-luma)/65.0))
    # анизотропная полоса Kajiya–Kay вдоль пучка + мягкая ямка прокола
    band = max(0.0, 1.0 - ((d + 0.12) / 0.55) ** 2)
    sheen = kajiya_sheen(d, kernel.angle, p) * band * 1.25
    crown_lift = 5.0 * dark * z ** 3
    brightness = (.42 + .58*diffuse) * occlusion * fiber
    brightness *= needle_dimple(sample.s_px, sample.length_px, 0.10)
    reflection = max(0.0, min(.32, (spec + sheen) * glint * .32))
    output = []
    for channel in rgb:
        base = max(0.0, min(1.0, channel * brightness / 255.0))
        tint = .20 + .80 * channel / 255.0
        value = base + (1.0-base) * reflection * tint
        output.append(max(0, min(255, round(value*255.0+crown_lift))))
    return tuple(output)


def run(value):
    """Пропуск для проверки последовательности узлов."""
    return bytes(value)
