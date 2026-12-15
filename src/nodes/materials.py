"""Оптические свойства нитей; полиэстер совместим с прежним шейдером."""
from src.errors import ChevronError

PRESETS = {
    'polyester': {},
    'rayon': {'sheen': 1.65, 'spec_exp': 1.6, 'ambient': 1.0,
              'diffuse': 0.95, 'fiber_amp': 0.65, 'puncture_k': 0.9},
    'cotton': {'sheen': 0.18, 'spec_exp': 0.7, 'ambient': 1.08,
               'diffuse': 0.9, 'fiber_amp': 2.4, 'puncture_k': 1.0},
    'metallic': {'sheen': 2.0, 'spec_exp': 2.4, 'ambient': 0.75,
                 'diffuse': 0.85, 'fiber_amp': 0.75, 'puncture_k': 0.85},
}
LIMITS = {'sheen': 1.0, 'spec_exp': 32.0, 'ambient': 1.5, 'diffuse': 1.5,
          'fiber_amp': 0.5, 'puncture_k': 1.0}


def apply(style, material):
    """Новый словарь значений; множители сохраняют выбранный пользователем стиль."""
    if material is None:
        return dict(style)
    if material not in PRESETS:
        raise ChevronError('params.range', f'неизвестный материал {material!r}')
    out = dict(style)
    for key, factor in PRESETS[material].items():
        out[key] = min(LIMITS[key], out[key] * factor)
    return out


def run(data):
    """Пропуск чужих данных в цепочке стенда."""
    return bytes(data)
