"""Проверка дополнительных параметров студии; пока не меняют отрисовку."""
import math

from src.errors import ChevronError

KEYS = ('max_stitch_len_px', 'fill_mode', 'thread_material', 'fabric_base', 'skip_bg')
CHOICES = {
    'fill_mode': ('auto', 'satin', 'tatami', 'chevron'),
    'thread_material': ('polyester', 'rayon', 'cotton', 'metallic'),
    'fabric_base': ('felt_dark', 'felt_light', 'gabardine', 'twill'),
}
DEFAULTS = {'max_stitch_len_px': 16.0, 'fill_mode': 'auto',
            'thread_material': 'polyester', 'fabric_base': 'felt_dark', 'skip_bg': True}


def validate(obj):
    """Проверить и вернуть только пять будущих настроек студии."""
    result = {key: obj.get(key, DEFAULTS[key]) for key in KEYS}
    length = result['max_stitch_len_px']
    if (isinstance(length, bool) or not isinstance(length, (int, float))
            or not 4 <= length <= 40 or not math.isfinite(length)):
        raise ChevronError('params.range', 'max_stitch_len_px вне 4..40')
    result['max_stitch_len_px'] = float(length)
    for key, choices in CHOICES.items():
        if not isinstance(result[key], str) or result[key] not in choices:
            raise ChevronError('params.range', f'{key}: неизвестное значение')
    if type(result['skip_bg']) is not bool:
        raise ChevronError('params.invalid', 'skip_bg должен быть логическим значением')
    return result
