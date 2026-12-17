# РЕЛЕЙ | печать: illuminati_relief

- SEAL-ID: **DFB2DD1E - Halenan - Utu**
- Статус: активно
- Ветка: `arena/dfe3af6c-dp-embroidery`
- Соседние хроники не тронуты: `Halenan-Utu`, `Orvena-Kai`.

## Назначение

Редизайн геометрии и шейдера стежка: тонкая живая нить с анизотропным
бликом Kajiya–Kay (+25%), микро-ступенью татами и сатиновыми колонками.
Финальный логотип сохраняет зелёный `#719d5e`, глубокий чёрный `#030402`
и золотой `#d4a017` раздельными слоями: 0° поле, 45° чёрные веки/лучи,
90° поперечная гладь на золотых дугах/контурном валике.

## Артефакты

| Путь | Тип | Примечание |
|---|---|---|
| `docs/relay/illuminati_relief/artifacts/illuminati_benchmark.png` | PNG 1600×1400 | трёхслойный высокодетальный рендер |
| `docs/relay/illuminati_relief/artifacts/crop_eye_macro.png` | PNG, 1:1 макро | глаз, веки, поперечная гладь дуг |
| `docs/relay/illuminati_relief/artifacts/crop_rays_macro.png` | PNG, 1:1 макро | лучи, вершина треугольника, угловые стыки |
| `docs/relay/illuminati_relief/JOURNAL.md` | MD | журнал диагноза и редизайна |
| `docs/relay/illuminati_relief/RELAY.md` | MD | этот файл |
| `Illuminati-Logo.svg` | SVG | входной контур эмблемы (исходник) |

## Статус волн

Финальная полировка: отдельные цветовые проходы отрендерены через
`src.engine.pipeline` при 1600×1400 и скомпонованы по альфа-каналу.
`tools/preview_illuminati.py` не изменялся. Макро-кадры приложены отдельно.

## Проверка

- `python -m unittest discover -s tests` → 36/36 OK.
- `python -m detprof build` → ЗЕЛЁНЫЙ (SEAL-ID DFB2DD1E, 50 файлов).
