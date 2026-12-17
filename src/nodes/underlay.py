"""Первый проход стежков и объединение слоёв по общему буферу высоты."""
import math


def active_tiles(samples, width, height):
    """Индексы только непустых блоков 16×16, без прохода по пустому холсту."""
    tiles = {}
    for index in samples:
        if 0 <= index < width * height:
            y, x = divmod(index, width)
            tiles.setdefault((x // 16, y // 16), []).append(index)
    return tiles


def underlay(out, labels, threads, samples, layout, height_buf):
    """Положить тёмную матовую поперечную нить до лицевого слоя."""
    w, h = out.width, out.height
    width = layout['thickness']
    mode = layout.get('fill_mode')
    satin = mode == 'satin'
    step, half = width * (.9 if satin else 1.35), width * (.8 if satin else .85) / 2
    angle = math.radians(layout.get('angle_deg', 0) + (0 if satin else 90))
    ca, sa = math.cos(angle), math.sin(angle)
    active = []
    for tile in active_tiles(samples, w, h).values():
        for i in tile:
            label, source = labels[i], samples[i]
            if label == 255 or label >= len(threads):
                continue
            y, x = divmod(i, w)
            dx, dy = x + .5 - w / 2, y + .5 - h / 2
            along, across = ca * dx + sa * dy, -sa * dx + ca * dy
            d = (across - (math.floor(across / step) + .5) * step) / half
            length = getattr(source, 'length_px', width * 4) * (.5 if satin else .65)
            position = along % max(.01, length)
            if abs(d) >= 1 or position < .2 or position > length - .2:
                continue
            raw = math.sqrt(max(0.0, 1.0 - d * d))
            height_buf[i] = raw * .55
            color = threads[label]
            out.rgb[3*i:3*i+3] = bytes(max(0, min(255, round(c * .92 * (.55 + .45*raw))))
                                           for c in color)
            out.alpha[i] = 255
            active.append(i)
    return active


def overlay(out, index, color, alpha):
    """Лицевой слой поверх подкладки с правильным учётом прозрачности."""
    behind = (out.alpha[index] * (255-alpha) + 127) // 255
    total = alpha + behind
    if total == 0:
        return
    for k in range(3):
        j = 3*index+k
        out.rgb[j] = (color[k]*alpha + out.rgb[j]*behind + total//2) // total
    out.alpha[index] = total


def run(value):
    """Пропуск для проверки цепочки узлов."""
    return bytes(value)
