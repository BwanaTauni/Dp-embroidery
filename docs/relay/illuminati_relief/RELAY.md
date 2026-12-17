# РЕЛЕЙ | печать: illuminati_relief

- SEAL-ID: **DFB2DD1E - Halenan - Utu**
- Статус: активно
- Ветка: `arena/dfe3af6c-dp-embroidery`
- Соседние хроники не тронуты: `Halenan-Utu`, `Orvena-Kai`.

## Назначение

Восстановлен оригинальный `Illuminati-Logo.svg` из вложения пользователя.
SVG содержит 69 сложных путей в исходном порядке, зелёные и тёмные цветовые
семейства. Никакая геометрия, отсутствующие золотые акценты или внешние лучи
не выдумывались. Два прохода вышивки: зелёный 0° и графитово-чёрный 45°.

## Артефакты

| Путь | Тип | Примечание |
|---|---|---|
| `docs/relay/illuminati_relief/artifacts/illuminati_benchmark.png` | PNG 1600×1400 | исходные контуры, вышитые в порядке слоёв SVG |
| `docs/relay/illuminati_relief/artifacts/crop_eye_macro.png` | PNG 640×640 | центральный глазной мотив, 1:1 |
| `docs/relay/illuminati_relief/artifacts/crop_rays_macro.png` | PNG 600×600 | вершина и стыки контуров; не лучи, их в оригинале нет |
| `docs/relay/illuminati_relief/JOURNAL.md` | MD | ход восстановления и параметры рендера |
| `docs/relay/illuminati_relief/RELAY.md` | MD | этот файл |
| `Illuminati-Logo.svg` | SVG | точная копия вложенного пользователем оригинала |

## Рендер

- Субпиксельное покрытие: 2× векторный supersampling, мягкое перекрытие
  стыков стежка около ±0.8 px.
- Физические параметры только для этого рендера: `valley=0.42`,
  `ao_floor=0.65`; графитовый гребневой блик чёрной нити до `#383a3e`.
- Заблокированные `TEXTURE_PRESETS` / `THREAD_MATERIALS` не менялись.
- `tools/preview_illuminati.py` не изменялся.

## Проверка

- `python -m unittest discover -s tests -p 'test_*.py'` → 36/36 OK.
- `python -m detprof build` → GREEN (SEAL-ID DFB2DD1E, 50 файлов).
