"""Лист на основе переданного SVG: python -m tools.preview_illuminati input.svg."""
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from src.engine import pipeline
from src.nodes.encode_png import encode_png
from src.nodes.fabric import make
from src.raster import Raster

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / 'detprof' / 'reports'
FONT = {
    '2': ('110', '001', '010', '100', '111'), '5': ('111', '100', '110', '001', '110'),
    '0': ('111', '101', '101', '101', '111'), '1': ('010', '110', '010', '010', '111'),
    '4': ('101', '101', '111', '001', '001'), '%': ('101', '001', '010', '100', '101'),
    ' ': ('000',) * 5, 'A': ('010', '101', '111', '101', '101'),
    'D': ('110', '101', '101', '101', '110'), 'E': ('111', '100', '110', '100', '111'),
    'H': ('101', '101', '111', '101', '101'), 'I': ('111', '010', '010', '010', '111'),
    'L': ('100', '100', '100', '100', '111'), 'N': ('101', '111', '111', '111', '101'),
    'C': ('111', '100', '100', '100', '111'), 'T': ('111', '010', '010', '010', '010'),
    'S': ('111', '100', '111', '001', '111'), 'K': ('101', '110', '100', '110', '101'),
    'Y': ('101', '101', '010', '010', '010'), 'P': ('110', '101', '110', '100', '100'),
    'U': ('101', '101', '101', '101', '111'), 'V': ('101', '101', '101', '101', '010'),
    'R': ('110', '101', '110', '101', '101'), 'O': ('111', '101', '101', '101', '111'),
    'M': ('101', '111', '111', '101', '101'), 'F': ('111', '100', '110', '100', '100'),
}


def normalized_svg(raw):
    """Убрать единицы px и масштабировать исходный холст без изменения фигур."""
    root = ET.fromstring(raw)
    width = float(root.get('width', '').removesuffix('px'))
    height = float(root.get('height', '').removesuffix('px'))
    if width <= 0 or height <= 0:
        raise ValueError('Неверные размеры SVG')
    if not root.get('viewBox'):
        root.set('viewBox', f'0 0 {width} {height}')
    scale = 512 / max(width, height)
    root.set('width', str(round(width * scale)))
    root.set('height', str(round(height * scale)))
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    return ET.tostring(root, encoding='unicode')


def render_logo(path, quality="enhanced", preset="silky"):
    """Полная цепочка: 512 пикселей, две нити и прозрачный фон."""
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        source = Path(tmp) / 'logo.svg'
        source.write_text(normalized_svg(path.read_bytes()), encoding='utf-8', newline='\n')
        req = {'version': 1, 'input': str(source), 'width': 512, 'height': 512,
               'colors': 2, 'fit': 'contain', 'fill_mode': 'short_45', 'thickness_px': 3.0,
               'render_quality': quality, 'shader_style': 'macro',
               'thread_material': 'rayon', 'skip_bg': True, 'texture_preset': preset}
        _, sewn, summary = pipeline(req)
        if sewn.alpha is None or len(summary['palette']) != 2:
            raise ValueError('Не получены прозрачность и две нити')
        if summary['angle_deg'] != 45.0:
            raise ValueError('Неверный угол стежков')
        return sewn


def on_dark(sewn):
    """Наложить прозрачную вышивку на тёмный войлок."""
    fabric = make(sewn.width, sewn.height, 'felt_dark')
    for i, alpha in enumerate(sewn.alpha):
        for k in range(3):
            j = 3 * i + k
            fabric.rgb[j] = (sewn.rgb[j] * alpha + fabric.rgb[j] * (255 - alpha) + 127) // 255
    return fabric


def paste(sheet, image, x, y):
    """Вставить непрозрачный кадр без изменения масштаба."""
    for row in range(image.height):
        start = (row * image.width) * 3
        target = ((y + row) * sheet.width + x) * 3
        sheet.rgb[target:target + image.width * 3] = image.rgb[start:start + image.width * 3]


def crop_250(image, x, y):
    """Увеличить область 200 на 200 ровно до 500 на 500 пикселей."""
    out = Raster.solid(500, 500, (255, 255, 255))
    for row in range(500):
        sy = y + row * 2 // 5
        for col in range(500):
            sx = x + col * 2 // 5
            src = (sy * image.width + sx) * 3
            dest = (row * 500 + col) * 3
            out.rgb[dest:dest + 3] = image.rgb[src:src + 3]
    return out


def label(sheet, text, x, y):
    """Подпись масштаба без внешних шрифтов."""
    for pos, ch in enumerate(text):
        for row, bits in enumerate(FONT[ch]):
            for col, bit in enumerate(bits):
                if bit == '1':
                    for dy in range(3):
                        for dx in range(3):
                            i = ((y + row * 3 + dy) * sheet.width + x + pos * 12
                                 + col * 3 + dx) * 3
                            sheet.rgb[i:i + 3] = b'\x20\x20\x20'


def save_sheet(pictures):
    """Четыре фактуры с одинаковым фрагментом и увеличением 250 процентов."""
    sheet = Raster.solid(1024, 1060, (235, 235, 235))
    for index, (title, sewn) in enumerate(pictures):
        x, y = 8 + (index % 2) * 508, 24 + (index // 2) * 528
        image = sewn.flatten((255, 255, 255))
        paste(sheet, crop_250(image, 155, 235), x, y)
        label(sheet, title + ' 250%', x + 4, y - 19)
    png = encode_png(sheet)
    for old in REPORTS.glob('preview_*.png'):
        old.unlink()
    target = REPORTS / 'preview_presets_2x2.png'
    target.write_bytes(png)
    return target


def main():
    if len(sys.argv) != 2:
        raise SystemExit('Укажите путь к SVG')
    path = Path(sys.argv[1])
    presets = (('SILKY', 'silky'), ('PLUSH', 'plush'),
               ('HEAVY', 'heavy'), ('MACRO RELIEF', 'macro_relief'))
    pictures = [(title, render_logo(path, 'enhanced', name)) for title, name in presets]
    print('Лист:', save_sheet(pictures))


if __name__ == '__main__':
    main()
