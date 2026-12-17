"""Мягкая сдвинутая тень приподнятого слоя на нижнюю вышивку."""
import math


def _kernel(sigma):
    radius = max(1, int(math.ceil(3*sigma)))
    weights = [math.exp(-.5*(i/sigma)**2) for i in range(-radius, radius+1)]
    total = sum(weights)
    return [v/total for v in weights]


def _blur_axis(data, width, height, weights, vertical):
    """Один проход разделимого размытия с нулём за границами."""
    out = [0.0] * (width*height)
    radius = len(weights)//2
    for y in range(height):
        for x in range(width):
            value = 0.0
            for i, weight in enumerate(weights):
                xx = x if vertical else x+i-radius
                yy = y+i-radius if vertical else y
                if 0 <= xx < width and 0 <= yy < height:
                    value += data[yy*width+xx] * weight
            out[y*width+x] = value
    return out


def gaussian(alpha, width, height, sigma):
    """Два прохода по маске: горизонтальный и вертикальный."""
    weights = _kernel(max(.25, sigma))
    data = [v/255.0 for v in alpha]
    return _blur_axis(_blur_axis(data, width, height, weights, False),
                      width, height, weights, True)


def _bilinear(data, width, height, x, y):
    x0, y0 = math.floor(x), math.floor(y)
    fx, fy = x-x0, y-y0
    total = 0.0
    for dx, dy, weight in ((0, 0, (1-fx)*(1-fy)), (1, 0, fx*(1-fy)),
                           (0, 1, (1-fx)*fy), (1, 1, fx*fy)):
        xx, yy = x0+dx, y0+dy
        if 0 <= xx < width and 0 <= yy < height:
            total += data[yy*width+xx] * weight
    return total


def _apply_shadow(image, receiver, mask, elevation, x0, y0, heights):
    w, h, mw, mh = image.width, image.height, mask.width, mask.height
    peak = elevation + (max(heights) if heights else 0.0)
    sigma = max(.5, peak*.5)
    blurred = gaussian(mask.alpha, mw, mh, sigma)
    weighted = gaussian([a*max(0.0, v) for a, v in zip(mask.alpha, heights)],
                        mw, mh, sigma) if heights is not None else None
    margin = math.ceil(peak*3+3)
    for y in range(max(0, y0-margin), min(h, y0+mh+margin)):
        for x in range(max(0, x0-margin), min(w, x0+mw+margin)):
            px, py = x-x0-.65*elevation, y-y0-.95*elevation
            strength = _bilinear(blurred, mw, mh, px, py)
            extra = _bilinear(weighted, mw, mh, px, py)/strength if weighted and strength else 0
            height = elevation + extra
            shadow = _bilinear(blurred, mw, mh, x-x0-.65*height, y-y0-.95*height)
            difference = max(0.0, min(1.0, (height-receiver[y*w+x])/.6))
            factor = 1.0-.30*shadow*difference
            for k in range(3):
                i = 3*(y*w+x)+k
                image.rgb[i] = round(image.rgb[i]*factor)


def _update_receiver(image, mask, receiver, elevation, x0, y0, heights):
    for y in range(mask.height):
        yy = y+y0
        if not 0 <= yy < image.height:
            continue
        for x in range(mask.width):
            xx, j = x+x0, y*mask.width+x
            if 0 <= xx < image.width and mask.alpha[j]:
                i = yy*image.width+xx
                height = elevation + (max(0.0, heights[j]) if heights is not None else 0.0)
                receiver[i] = max(receiver[i], height)


def cast(image, mask, receiver_height, elevation, x0=0, y0=0, height_map=None):
    """Мягкая тень фактической высоты и сохранение высоты поверхности."""
    if (len(receiver_height) != image.width*image.height or mask.alpha is None or
            elevation <= 0 or
            (height_map is not None and len(height_map) != mask.width*mask.height)):
        raise ValueError('неверная маска или буфер высот')
    _apply_shadow(image, receiver_height, mask, elevation, x0, y0, height_map)
    _update_receiver(image, mask, receiver_height, elevation, x0, y0, height_map)


def draw_seam(out, i, sample, shader, color, threads, height_buf):
    """Наложить два цвета в указанном порядке и сохранить их физическую высоту."""
    from src.nodes.fill_tatami import shade_layers, _height
    from src.nodes.underlay import overlay
    if sample is None:
        return False
    pixel, alpha = shade_layers(shader, color, sample, height_buf, i)
    other = getattr(sample, 'seam_other', None)
    if other is None or not hasattr(shader, 'kernel'):
        if pixel is not None:
            overlay(out, i, pixel, alpha)
        return pixel is not None
    bottom, lower = shade_layers(shader, threads[sample.seam_label], other)
    if height_buf is not None:
        height_buf[i] = max(height_buf[i], _height(other, shader))
    order = ((pixel, alpha), (bottom, lower)) if sample.seam_front else (
        (bottom, lower), (pixel, alpha))
    for rgb, opacity in order:
        if rgb is not None and opacity:
            overlay(out, i, rgb, opacity)
    return bool((pixel is not None and alpha) or (bottom is not None and lower))


def run(value):
    """Пропуск для проверки последовательности узлов."""
    return bytes(value)
