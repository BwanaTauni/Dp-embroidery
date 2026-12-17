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


def cast(image, mask, receiver_height, elevation, x0=0, y0=0):
    """Затемнить только поверхность ниже слоя и сохранить высоты приёмника."""
    w, h = image.width, image.height
    mw, mh = mask.width, mask.height
    if len(receiver_height) != w*h or mask.alpha is None or elevation <= 0:
        raise ValueError('неверная маска или буфер высот')
    blurred = gaussian(mask.alpha, mw, mh, max(.5, elevation*.5))
    dx, dy = .65*elevation, .95*elevation
    margin = math.ceil(elevation*3+3)
    for y in range(max(0, y0-margin), min(h, y0+mh+margin)):
        for x in range(max(0, x0-margin), min(w, x0+mw+margin)):
            i = y*w+x
            if receiver_height[i] >= elevation-.001:
                continue
            shadow = _bilinear(blurred, mw, mh, x-x0-dx, y-y0-dy)
            factor = 1.0-.30*shadow
            for k in range(3):
                image.rgb[3*i+k] = round(image.rgb[3*i+k]*factor)
    for y in range(mh):
        yy = y+y0
        if not 0 <= yy < h:
            continue
        for x in range(mw):
            xx = x+x0
            if 0 <= xx < w and mask.alpha[y*mw+x]:
                i = yy*w+xx
                receiver_height[i] = max(receiver_height[i], elevation)


def run(value):
    """Пропуск для проверки последовательности узлов."""
    return bytes(value)
