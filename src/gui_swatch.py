"""Небольшой интерактивный образец стежков без повторного расчёта изображения."""
import math

try:
    import tkinter as tk
    from tkinter import ttk
except ModuleNotFoundError as exc:
    if exc.name not in ('tkinter', '_tkinter'):
        raise
    tk = ttk = None

from src.nodes.stitch import Shader
from src.thread_config import row_spacing


def render_swatch(thickness, angle, length, density, sheen, puncture, mode, material):
    """Сформировать 64×64 PPM с действующими настройками нити."""
    sh = Shader({'sheen': sheen, 'puncture_k': puncture}, thickness, material, silky=True)
    angle = math.radians(angle)
    c, s = math.cos(angle), math.sin(angle)
    gap = row_spacing(thickness, density)
    rgb = bytearray(b'P6\n64 64\n255\n')
    cache = {}
    for y in range(64):
        for x in range(64):
            dx, dy = x - 31.5, y - 31.5
            along, across = c * dx + s * dy, -s * dx + c * dy
            row = math.floor(across / gap)
            v = across - (row + 0.5) * gap
            if abs(v) > max(thickness / 2, sh.style['min_half_px']):
                rgb.extend((255, 255, 255))
                continue
            shift = (row & 1) * 0.5 if mode in ('tatami', 'auto') else 0.0
            u = 2 * ((along / length + shift) % 1.0) - 1
            key = (round(u * 12), round(v * 3), row & 3)
            if key not in cache:
                sample = (key[0] / 12, key[1] / 3, key[2], key[2], 1.0)
                color = sh.shade((75, 112, 188), sample)
                alpha = sh.coverage(sample) if color else 0
                cache[key] = (bytes(255 - alpha + (channel * alpha + 127) // 255
                                    for channel in color) if color else b'\xff\xff\xff')
            rgb.extend(cache[key])
    return bytes(rgb)


class Swatch(ttk.Frame if ttk else object):
    """Образец, обновляемый при изменении ползунков и переключателей."""

    def __init__(self, parent, variables, modes, materials):
        if ttk is None:
            raise RuntimeError('Для окна нужен tkinter в составе Python')
        super().__init__(parent)
        self.variables, self.modes, self.materials = variables, modes, materials
        self.pending = None
        self.picture = ttk.Label(self)
        self.picture.pack()
        for var in variables:
            var.trace_add('write', self._changed)
        self._changed()

    def _changed(self, *_):
        if self.pending is None:
            self.pending = self.after_idle(self._draw)

    def _draw(self):
        self.pending = None
        vals = [var.get() for var in self.variables]
        vals[-2], vals[-1] = self.modes[vals[-2]], self.materials[vals[-1]]
        ppm = render_swatch(*vals)
        self.image = tk.PhotoImage(master=self, data=ppm, format='PPM').zoom(2, 2)
        self.picture.configure(image=self.image)
