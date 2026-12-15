"""Оптические свойства нитей; полиэстер совместим с прежним шейдером."""
from src.errors import ChevronError
import src.thread_config as config

PRESETS = config.MATERIAL_PRESETS
LIMITS = config.MATERIAL_LIMITS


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
