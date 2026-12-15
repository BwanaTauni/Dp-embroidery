"""Встроенный каталог 64 классических цветов ниток."""

import math

from src.errors import ChevronError


class ThreadColor(dict):
    """Цвет с доступом и по ключу, и по имени поля."""

    def __init__(self, index, name, hex_value, name_ru):
        rgb = tuple(int(hex_value[i:i + 2], 16) for i in (1, 3, 5))
        super().__init__(id=f"T{index:02d}", code=f"T{index:02d}", name=name,
                         name_ru=name_ru, hex=hex_value, rgb=rgb)

    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


_DATA = [
    ('Black', '#000000', 'Чёрный'),
    ('Charcoal', '#2B2B2B', 'Угольный'),
    ('Dark Gray', '#4B4B4B', 'Тёмно-серый'),
    ('Gray', '#707070', 'Серый'),
    ('Silver', '#A0A0A0', 'Серебряный'),
    ('Light Gray', '#C8C8C8', 'Светло-серый'),
    ('White', '#FFFFFF', 'Белый'),
    ('Ivory', '#F5EEDC', 'Слоновая кость'),
    ('Burgundy', '#6B1028', 'Бордовый'),
    ('Wine', '#8B1E3F', 'Винный'),
    ('Garnet', '#A32942', 'Гранатовый'),
    ('Crimson', '#C12B3A', 'Малиново-красный'),
    ('Scarlet', '#E53935', 'Алый'),
    ('Coral', '#FF6F61', 'Коралловый'),
    ('Salmon', '#F4A6A0', 'Лососёвый'),
    ('Rose', '#D96C8A', 'Розовый'),
    ('Rust', '#A8431C', 'Ржавый'),
    ('Burnt Orange', '#C65A20', 'Жжёный оранжевый'),
    ('Orange', '#E8791A', 'Оранжевый'),
    ('Tangerine', '#FF9F1C', 'Мандариновый'),
    ('Gold', '#D4A017', 'Золотой'),
    ('Amber', '#F2C14E', 'Янтарный'),
    ('Lemon', '#F7E65A', 'Лимонный'),
    ('Pale Yellow', '#FFF2A8', 'Бледно-жёлтый'),
    ('Deep Green', '#123524', 'Глубокий зелёный'),
    ('Forest', '#1F5A3A', 'Лесной'),
    ('Emerald', '#2E8B57', 'Изумрудный'),
    ('Leaf', '#4FA34A', 'Листовой'),
    ('Olive', '#6B7A2E', 'Оливковый'),
    ('Moss', '#8A9A4A', 'Моховый'),
    ('Sage', '#A8C69A', 'Шалфейный'),
    ('Mint', '#78D6B2', 'Мятный'),
    ('Navy', '#14213D', 'Тёмно-синий'),
    ('Midnight', '#1E3A5F', 'Полночный'),
    ('Royal Blue', '#2457C5', 'Королевский синий'),
    ('Cobalt', '#2E73D2', 'Кобальтовый'),
    ('Sky Blue', '#57A6E8', 'Небесный'),
    ('Azure', '#3CC7E8', 'Лазурный'),
    ('Teal', '#1F8F9A', 'Бирюзово-синий'),
    ('Pale Blue', '#A8D8F0', 'Бледно-голубой'),
    ('Plum', '#4B1D4F', 'Сливовый'),
    ('Eggplant', '#5B2A66', 'Баклажановый'),
    ('Violet', '#7030A0', 'Фиолетовый'),
    ('Purple', '#8E44AD', 'Пурпурный'),
    ('Lavender', '#B57EDC', 'Лавандовый'),
    ('Lilac', '#D3B6F0', 'Сиреневый'),
    ('Orchid', '#D16BA5', 'Орхидейный'),
    ('Mauve', '#A66A8A', 'Пыльно-лиловый'),
    ('Espresso', '#3B2418', 'Эспрессо'),
    ('Chocolate', '#5A3424', 'Шоколадный'),
    ('Cocoa', '#7A4A2E', 'Какао'),
    ('Chestnut', '#985A36', 'Каштановый'),
    ('Tan', '#C18A5A', 'Загорелый'),
    ('Sand', '#D8B48A', 'Песочный'),
    ('Beige', '#E8D3B0', 'Бежевый'),
    ('Cream', '#FFF8E7', 'Кремовый'),
    ('Turquoise', '#20B2AA', 'Бирюзовый'),
    ('Aqua', '#48D1CC', 'Аквамариновый'),
    ('Peach', '#FFCBA4', 'Персиковый'),
    ('Apricot', '#F4B183', 'Абрикосовый'),
    ('Blush', '#F8C8DC', 'Румяный'),
    ('Dusty Pink', '#D8A1B0', 'Пыльно-розовый'),
    ('Mustard', '#B89B2E', 'Горчичный'),
    ('Khaki', '#A6A060', 'Хаки')
]
CATALOG = tuple(ThreadColor(index, *row) for index, row in enumerate(_DATA, 1))
THREADS = CATALOG
THREAD_CATALOG = CATALOG
CATALOG_BY_ID = {item.id: item for item in CATALOG}
CATALOG_BY_HEX = {item.hex: item for item in CATALOG}
CATALOG_BY_RGB = {item.rgb: item for item in CATALOG}
CATALOG_BY_NAME = {item.name.casefold(): item for item in CATALOG}
CATALOG_BY_NAME.update({item.name_ru.casefold(): item for item in CATALOG})


def redmean_distance(a, b):
    r = (a[0] + b[0]) / 2
    dr, dg, db = a[0]-b[0], a[1]-b[1], a[2]-b[2]
    return math.sqrt((2+r/256)*dr*dr + 4*dg*dg + (2+(255-r)/256)*db*db)


def min_pairwise_distance():
    return min(redmean_distance(a.rgb, b.rgb)
               for i, a in enumerate(CATALOG) for b in CATALOG[i+1:])


MIN_DISTANCE = min_pairwise_distance()
MIN_REDMEAN_DISTANCE = MIN_DISTANCE


def validate_catalog(min_distance=24):
    if len(CATALOG) != 64 or len(CATALOG_BY_HEX) != 64 or len(CATALOG_BY_NAME) < 64:
        raise ChevronError("invalid_color", detail="Каталог должен содержать 64 разных цвета.")
    if MIN_DISTANCE < min_distance:
        raise ChevronError("invalid_color", detail="Цвета каталога слишком близки.")
    return True


def get_thread(value):
    if isinstance(value, ThreadColor):
        return value
    if type(value) is int:
        return CATALOG[value] if 0 <= value < len(CATALOG) else None
    if isinstance(value, str):
        key = value.strip()
        if key.upper() in CATALOG_BY_ID:
            return CATALOG_BY_ID[key.upper()]
        if key.upper() in CATALOG_BY_HEX:
            return CATALOG_BY_HEX[key.upper()]
        if not key.startswith("#") and ("#" + key.upper()) in CATALOG_BY_HEX:
            return CATALOG_BY_HEX["#" + key.upper()]
        return CATALOG_BY_NAME.get(key.casefold())
    if isinstance(value, (tuple, list)) and len(value) == 3:
        return CATALOG_BY_RGB.get(tuple(value))
    return None


def catalog():
    return CATALOG


def run(value):
    if value is None or isinstance(value, (bytes, bytearray, memoryview)) and not value:
        return None
    return get_thread(value) if value is not None else None


validate_catalog()
__all__ = ["ThreadColor", "CATALOG", "THREADS", "THREAD_CATALOG", "CATALOG_BY_ID",
           "CATALOG_BY_HEX", "CATALOG_BY_RGB", "CATALOG_BY_NAME", "MIN_DISTANCE",
           "MIN_REDMEAN_DISTANCE", "min_pairwise_distance", "validate_catalog",
           "redmean_distance", "get_thread", "catalog", "run"]
