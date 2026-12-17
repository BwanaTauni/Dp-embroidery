# РЕЛЕЙ | печать: illuminati_relief

- SEAL-ID: **DFB2DD1E - Halenan - Utu**
- Статус: активно
- Ветка: `arena/dfe3af6c-dp-embroidery`
- Соседние хроники не тронуты: `Halenan-Utu`, `Orvena-Kai`.

## Назначение

Редизайн геометрии и шейдера стежка: устранение эффекта «деревянных
сосисок / линолеумных планок» в пользу тонкой золотой нити с
анизотропным бликом Kajiya–Kay, микро-ступенью татами и сатиновыми
колонками.

## Артефакты

| Путь | Тип | Примечание |
|---|---|---|
| `docs/relay/illuminati_relief/artifacts/illuminati_benchmark.png` | PNG 900×800 | бенчмарк до/после редизайна |
| `docs/relay/illuminati_relief/JOURNAL.md` | MD | журнал диагноза и редизайна |
| `docs/relay/illuminati_relief/RELAY.md` | MD | этот файл |
| `Illuminati-Logo.svg` | SVG | входной контур эмблемы (исходник) |

## Открытые волны (DetProf W14)

1. `CODE:src/physical_config.py,src/nodes/yarn_shader.py,MAP.md` — ядро
   шейдера и пресетов (ЗЕЛЁНЫЙ, сборка прошла).
2. `CODE:docs/relay/illuminati_relief/JOURNAL.md,docs/relay/illuminati_relief/RELAY.md`
   — документация хроники.
3. `CODE:docs/relay/illuminati_relief/artifacts/illuminati_benchmark.png,Illuminati-Logo.svg`
   — бенчмарк-артефакт и исходный SVG.

## Проверка

- `python -m unittest discover -s tests` → 36/36 OK.
- `python -m detprof build` → ЗЕЛЁНЫЙ (SEAL-ID DFB2DD1E, 50 файлов).
