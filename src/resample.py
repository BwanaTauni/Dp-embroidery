"""Подгонка растра к целевому размеру (width, height) движка Chevron Stitch Renderer.

Режимы подгонки:
  * contain — вписать целиком с сохранением пропорций, поля прозрачные;
  * cover   — заполнить весь кадр с сохранением пропорций, лишнее по центру
              отрезается;
  * stretch — растянуть точно на весь кадр без сохранения пропорций.

Масштабирование: уменьшение и равный размер — билинейное (плавное),
увеличение — по ближайшему пикселю (правило детерминированное и простое).

Билинейное масштабирование целочисленное: координата центра пикселя
pos = (d + 0.5) * src / dst - 0.5, веса — доли 0..256 (сумма ровно 256),
итог = (сумма + 32768) >> 16. Прозрачность обрабатывается через
преумножение на альфу (rgb * a), чтобы не было тёмной каймы; после
интерполяции цвет делится обратно на альфу.
"""
from __future__ import annotations

from src.errors import EXIT_OK, ChevronError
from src.raster import MAX_PIXELS, MAX_SIDE, Raster

MODES = ("contain", "cover", "stretch")


def _check_target(dw, dh):
    """Целевой размер: целые (не bool), 1..MAX_SIDE, площадь в пределах лимита."""
    for side in (dw, dh):
        if type(side) is not int or side < 1 or side > MAX_SIDE:
            raise ChevronError("params.range", f"целевой размер {dw}x{dh}")
    if dw * dh > MAX_PIXELS:
        raise ChevronError("params.range", f"целевая площадь {dw * dh}")


def _weights(dst, src):
    """Веса билинейного масштаба по одной оси: [(i0, i1, w0, w1)], w0+w1=256."""
    out = []
    for d in range(dst):
        pos = (d + 0.5) * src / dst - 0.5
        if pos <= 0.0:
            out.append((0, 0, 256, 0))
            continue
        if pos >= src - 1:
            out.append((src - 1, src - 1, 256, 0))
            continue
        i0 = min(int(pos), src - 1)
        f = int((pos - i0) * 256 + 0.5)
        if f == 256:
            i0, f = min(i0 + 1, src - 1), 0
        out.append((i0, min(i0 + 1, src - 1), 256 - f, f))
    return out


def _nearest_index(dst, src):
    """Индекс источника по ближайшему для каждой цели: [i0, i1, ...]."""
    return [(d * src) // dst for d in range(dst)]


def resize_nearest(src, dw, dh):
    """Масштаб по ближайшему пикселю (увеличение и равный размер)."""
    _check_target(dw, dh)
    sw = src.width
    xs, ys = _nearest_index(dw, sw), _nearest_index(dh, src.height)
    rgb = bytearray(dw * dh * 3)
    alpha = None if src.alpha is None else bytearray(dw * dh)
    for oy, sy in enumerate(ys):
        row_out, row_in = oy * dw * 3, sy * sw * 3
        for ox, sx in enumerate(xs):
            j, i = row_out + ox * 3, row_in + sx * 3
            rgb[j:j + 3] = src.rgb[i:i + 3]
            if alpha is not None:
                alpha[oy * dw + ox] = src.alpha[sy * sw + sx]
    return Raster(dw, dh, rgb, alpha)


def _bilinear_opaque(src, dw, dh, xw, yw):
    """Билинейный масштаб непрозрачного растра: RGB без преумножения."""
    three = src.width * 3
    rgb_in, rgb_out = src.rgb, bytearray(dw * dh * 3)
    for oy, (j0, j1, wy0, wy1) in enumerate(yw):
        r0, r1, o0 = j0 * three, j1 * three, oy * dw * 3
        for ox, (i0, i1, wx0, wx1) in enumerate(xw):
            p00, p10 = r0 + i0 * 3, r0 + i1 * 3
            p01, p11 = r1 + i0 * 3, r1 + i1 * 3
            for c in range(3):
                top = rgb_in[p00 + c] * wx0 + rgb_in[p10 + c] * wx1
                bot = rgb_in[p01 + c] * wx0 + rgb_in[p11 + c] * wx1
                rgb_out[o0 + ox * 3 + c] = (top * wy0 + bot * wy1 + 32768) >> 16
    return Raster(dw, dh, rgb_out, None)


def _bilinear_alpha(src, dw, dh, xw, yw):
    """Билинейный масштаб с прозрачностью: rgb преумножается на альфу."""
    sw, n = src.width, dw * dh
    a_in, rgb_in = src.alpha, src.rgb
    rgb_out, a_out = bytearray(n * 3), bytearray(n)
    for oy, (j0, j1, wy0, wy1) in enumerate(yw):
        for ox, (i0, i1, wx0, wx1) in enumerate(xw):
            pts = (j0 * sw + i0, j0 * sw + i1, j1 * sw + i0, j1 * sw + i1)
            wts = (wx0 * wy0, wx1 * wy0, wx0 * wy1, wx1 * wy1)
            acc = [0, 0, 0, 0]
            for p, w in zip(pts, wts):
                a = a_in[p]
                for c in range(3):
                    acc[c] += rgb_in[p * 3 + c] * a * w
                acc[3] += a * w
            o = oy * dw + ox
            a_out[o] = (acc[3] + 32768) >> 16
            if a_out[o]:
                den = 2 * a_out[o]
                for c in range(3):
                    prem = (acc[c] + 32768) >> 16
                    rgb_out[o * 3 + c] = min(255, (prem * 2 + a_out[o]) // den)
    return Raster(dw, dh, rgb_out, a_out)


def resize_bilinear(src, dw, dh):
    """Билинейный масштаб (уменьшение и равный размер)."""
    _check_target(dw, dh)
    xw, yw = _weights(dw, src.width), _weights(dh, src.height)
    if src.alpha is None:
        return _bilinear_opaque(src, dw, dh, xw, yw)
    return _bilinear_alpha(src, dw, dh, xw, yw)


def resize(src, dw, dh):
    """Масштаб к (dw, dh): обе оси не больше источника — билинейный, иначе ближайший."""
    _check_target(dw, dh)
    if dw <= src.width and dh <= src.height:
        return resize_bilinear(src, dw, dh)
    return resize_nearest(src, dw, dh)


def _contain_dims(sw, sh, dw, dh):
    """Размер вписанной картинки (contain): влезает целиком, пропорции те же."""
    if sw * dh >= sh * dw:
        return dw, max(1, min(dh, (sh * dw * 2 + sw) // (2 * sw)))
    return max(1, min(dw, (sw * dh * 2 + sh) // (2 * sh))), dh


def _cover_dims(sw, sh, dw, dh):
    """Размер закрывающей картинки (cover): не меньше кадра по обеим осям."""
    if sw * dh >= sh * dw:
        return max(dw, (sw * dh + sh - 1) // sh), dh
    return dw, max(dh, (sh * dw + sw - 1) // sw)


def _blit(dst, block, dx, dy):
    """Скопировать блок в dst со сдвигом (dx, dy); края уже в пределах dst."""
    bw, dw = block.width, dst.width
    b_alpha = block.alpha if block.alpha is not None else b"\xff" * (bw * block.height)
    for y in range(block.height):
        di, si = (dy + y) * dw + dx, y * bw
        dst.rgb[di * 3:(di + bw) * 3] = block.rgb[si * 3:(si + bw) * 3]
        if dst.alpha is not None:
            dst.alpha[di:di + bw] = b_alpha[si:si + bw]


def _crop_into(out, block, cx, cy):
    """Вырезать из block окно размером out со сдвигом (cx, cy)."""
    bw, ow = block.width, out.width
    for y in range(out.height):
        si = (cy + y) * bw + cx
        di = y * ow
        out.rgb[di * 3:(di + ow) * 3] = block.rgb[si * 3:(si + ow) * 3]
        if out.alpha is not None:
            out.alpha[di:di + ow] = block.alpha[si:si + ow]


def fit(src, dw, dh, mode):
    """Подогнать растр к (dw, dh) в режиме contain/cover/stretch. -> Raster."""
    if mode not in MODES:
        raise ChevronError("params.invalid", f"режим подгонки {mode!r}")
    _check_target(dw, dh)
    if mode == "stretch":
        return resize(src, dw, dh)
    sw, sh = src.width, src.height
    if mode == "contain":
        nw, nh = _contain_dims(sw, sh, dw, dh)
        block = resize(src, nw, nh)
        if (nw, nh) == (dw, dh):
            return block
        out = Raster.blank(dw, dh)
        _blit(out, block, (dw - nw) // 2, (dh - nh) // 2)
        return out
    nw, nh = _cover_dims(sw, sh, dw, dh)
    block = resize(src, nw, nh)
    if (nw, nh) == (dw, dh):
        return block
    out = Raster(dw, dh, bytes(dw * dh * 3),
                 None if block.alpha is None else bytes(dw * dh))
    _crop_into(out, block, (nw - dw) // 2, (nh - dh) // 2)
    return out


def _raises(kind, fn):
    """Вызов обязан дать ChevronError ровно этого вида."""
    try:
        fn()
    except ChevronError as exc:
        return exc.kind == kind
    return False


def _rows(raster):
    """Пиксели растра по строкам сверху вниз."""
    return [[raster.pixel(x, y) for x in range(raster.width)]
            for y in range(raster.height)]


def selftest():
    """Самопроверка: режимы, веса, прозрачность, отказы. -> 0 или 20."""
    line = Raster(2, 1, bytes((0, 0, 0, 200, 100, 50)))
    solid = Raster.solid(2, 2, (10, 20, 30))
    alpha = Raster(2, 1, bytes((255, 0, 0, 0, 255, 0)), bytes((0, 255)))
    wide = Raster(4, 2, bytes((255, 0, 0)) * 8)
    red_black = [p[:3] for p in _rows(resize_nearest(line, 4, 1))[0]]
    cw = fit(wide, 4, 4, "contain")
    checks = [
        red_black == [(0, 0, 0), (0, 0, 0), (200, 100, 50), (200, 100, 50)],
        resize_bilinear(line, 1, 1).pixel(0, 0) == (100, 50, 25, 255),
        _rows(resize_bilinear(solid, 3, 3)) == [[(10, 20, 30, 255)] * 3] * 3,
        _rows(resize(solid, 4, 4)) == [[(10, 20, 30, 255)] * 4] * 4,
        _weights(4, 2) == [(0, 0, 256, 0), (0, 1, 192, 64),
                           (0, 1, 64, 192), (1, 1, 256, 0)],
        fit(solid, 4, 4, "contain").pixel(3, 3) == (10, 20, 30, 255),
        fit(line, 4, 4, "contain").pixel(1, 0) == (0, 0, 0, 0),
        cw.pixel(0, 0)[3] == 0 and cw.pixel(0, 1) == (255, 0, 0, 255),
        fit(wide, 2, 4, "cover").width == 2 and fit(wide, 2, 4, "cover").is_opaque(),
        fit(line, 1, 1, "stretch").pixel(0, 0) == (100, 50, 25, 255),
        fit(alpha, 1, 1, "stretch").pixel(0, 0) == (0, 254, 0, 128),
        resize_nearest(alpha, 1, 1).pixel(0, 0) == (255, 0, 0, 0),
        _raises("params.invalid", lambda: fit(solid, 2, 2, "zoom")),
        _raises("params.range", lambda: fit(solid, 0, 2, "stretch")),
        _raises("params.range", lambda: resize(solid, 2, True)),
        _raises("params.range", lambda: resize(solid, MAX_SIDE + 1, 1)),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка resample: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
