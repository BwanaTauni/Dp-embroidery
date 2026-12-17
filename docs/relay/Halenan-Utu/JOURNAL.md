# Журнал работы

## Предыдущая запись

Создана отдельная хроника Halenan-Utu. На волнах W89–W93 добавлены фазовое поле глади, модель
света нити, раскладка татами и тени листов. Инициализация раньше вызвала красную проверку из-за
служебного файла вне билета. По запросу файл удалён, хроника выбирается по каталогу. После
исправления 36 тестов прошли; DetProf был жёлтым с нулём нарушений. Визуальные листы показывают
различия материалов, но качество бликов, стыков и типографики требует дальнейшей проверки. Общего
ускорения всех листов нет.

![Герб](artifacts/preview_test_1_crest.png)
![Типографика](artifacts/preview_test_2_typography.png)
![Матрица](artifacts/preview_test_3_matrix.png)

---

# Commercial Studio UI & Per-Layer Scene Architecture

## Состояние и границы

- Ветка: `arena/954e3bbd-dp-embroidery`.
- База ревью: `309ccbc37cc13e935c301ff63c9abddce6d02adf`.
- `python -m tools.relay init` выбрал этот каталог: `docs/relay/Halenan-Utu`.
- Вклад этой записи — архитектурный план; W1–W8 не видны на указанной базе.
- Реализацию S1–S17 начинать только после попадания W1–W8 в эту ветку и прохождения их
  обязательных проверок. Не переделывать физическое ядро W1–W8.
- В этой записи не заявлены запуск тестов или DetProf.

## Цель

Добавить в стандартный `tkinter`-интерфейс режимы `[ Простой | Профи ]`, физический масштаб
пялец, интерактивное сравнение до/после, выбор области вышивки и назначения стиля стежков каждому
SVG-объекту или растровой цветовой компоненте. Studio-модель остаётся внутренней; старый API и
RenderRequest v1 продолжают работать без новых ключей.

## Текущая архитектура и границы совместимости

- `src/app.py`: `Application`, `_request()`, выбор файла, поток расчёта, показ результата и
  сохранение PNG.
- `src/engine.py`: `load_input`, `pipeline`, `render_request`, `run(data)`; рендерер и self-test
  сейчас собраны в одном модуле.
- `src/params.py`: строгая валидация RenderRequest v1, неизвестные ключи запрещены. Studio-поля
  сюда не добавлять.
- `src/studio_params.py`: отдельные существующие настройки студии.
- `src/nodes/svg_scene.py`, `svg_raster.py`, `svg_path.py` и `load_image.py`: разбор SVG,
  растрирование, геометрия путей и загрузка входа.
- `src/gui_canvas.py`: два синхронных окна до/после; `gui_palette.py` и `gui_swatch.py` отвечают
  за палитру и образцы. `resample.py` работает в пикселях и не предоставляет интерактивную
  область.
- `src/__main__.py` маршрутизирует CLI или GUI. `contracts/REGISTRY.json` имеет пустой
  `contracts`-объект.
- Сохранить `NODE`-контракты, ID узлов, CLI-конверт, старые форматы результата,
  `engine.pipeline()`, `load_input`, `render_request`, `run(data)`, `app.Application`,
  `Application._request()` и `app.main()`.
- Не менять `contracts/REGISTRY.json`. `params.validate_request()` и его RenderRequest v1
  остаются строгими и неизменными.
- Исходные семь E2E-хешей из тестов — неизменяемые проверки совместимости. Не перегенерировать их
  для принятия новой реализации.

## Физический масштаб и геометрия

Studio хранит физические размеры пялец в миллиметрах и DPI. Коэффициент един для геометрии,
масок, ширины нити и максимальной длины стежка:

```text
px_per_mm = dpi / 25.4
width_px  = max(1, floor(patch_width_mm  * px_per_mm + 0.5))
height_px = max(1, floor(patch_height_mm * px_per_mm + 0.5))
length_px = length_mm * px_per_mm
```

Округление размеров — half-up для положительных величин. `px_per_mm` и целые размеры производны,
не являются независимыми редактируемыми полями.

До любой аллокации проверить конечность и положительность миллиметров/DPI, целочисленный
результат сторон, лимит стороны и `MAX_PIXELS` из текущего растрового контракта. Отклонять `bool`
вместо чисел и значения, которые переполняют лимит. Не менять текущие пределы растра. В UI
показывать DPI и производный `px_per_mm`; внутренние старые px-параметры получать только
умножением физического значения на этот коэффициент.

SVG-нормализатор переводит абсолютные CSS/SVG-единицы в физическую систему до использования
существующего парсера: `mm`, `cm`, `in`, `pt`, `pc` и `px` (96 CSS px на дюйм). `viewBox` задаёт
координатную систему геометрии; относительные/неоднозначные размеры без пригодного `viewBox`
отклонять понятной ошибкой. Текущий `svg_scene._dims` принимает только числовые атрибуты, поэтому
адаптер нормализации не должен менять старый контракт узла.

Сохранять отношение сторон по умолчанию (`contain`; `cover` — только как явный режим с обрезкой).
Искажение допускается лишь при явном `stretch`. Преобразовать SVG и растровый вход в координаты
физического холста до сборки масок. Degenerate-фильтр работает после этого преобразования:
удалить повторные соседние точки, отключать заливку только при менее чем трёх различных точках
или нулевой площади в пределах численной погрешности, отключать обводку только при нулевой длине.
Не отбрасывать малый, но ненулевой объект по произвольному порогу в пикселях. Для каждого
отключённого элемента сохранить стабильный ID и причину в `disabled_features`.

## Studio-модели

Studio-типы — внутренние неизменяемые value objects; их не сериализовать как новые поля
RenderRequest v1. `alpha` — row-major `bytes` uint8, длиной `width * height`; маска задаётся
только локальным bbox на холсте.

```python
PhysicalScale(
    patch_width_mm, patch_height_mm, dpi, px_per_mm, width_px, height_px)
RegionCrop(x0, y0, x1, y1)  # half-open, patch pixels
LayerMask(x0, y0, width, height, alpha)  # bbox-local alpha
LayerAssignment(
    fill_style, angle_deg, thread_width_mm, max_stitch_length_mm,
    density, texture_preset, thread_material, underlay, quality, thread_id)
SceneLayer(
    id, name, kind, z_order, source_color, source_geometry, mask,
    assignment, visible=True)
DisabledFeature(id, source_item_index, role, reason)
StudioScene(
    scale, layers, source_kind, source_digest, crop,
    disabled_features=())
```

`RegionCrop` — `None` для полного холста; иначе `0 <= x0 < x1 <= width_px` и
`0 <= y0 < y1 <= height_px`. `source_geometry` хранит нормализованную векторную геометрию SVG
или `None` для растра; `mask` остаётся bbox-local, `assignment` — полный эффективный профиль.
Частичные overrides хранятся в StudioRequest по стабильному ID; отсутствующее поле наследует global.

StudioRequest имеет отдельную версию и строгий validator: неизвестные поля, плохие типы, NaN/Inf,
неверные enum и несуществующие ID отклонять до рендера. UI mode влияет на редактор, не на legacy
request. Studio-поля не прокидывать через `params.validate_request()`.

## Scene: SVG, растр, ID и слойность

SVG-парсер уже возвращает фигуры в порядке обхода, paint и подпути. Каждый shape даёт отдельный
слой заливки и/или обводки; при двух paint-ролях порядок слоёв сохраняет SVG paint order (fill
перед stroke в рамках фигуры). Геометрия пересчитывается в patch pixels. ID детерминирован из
индекса drawing-item, роли/типа и SHA-256 канонической геометрии. `source_digest` — SHA-256
исходных байтов; слой сохраняет исходный RGB, геометрию и bbox-маску.

Растр сначала детерминированно квантовать, затем разбить каждый индекс палитры на 4-связные
компоненты. Зафиксировать порядок палитры, обход соседей и сканирование сверху вниз/слева
направо. ID компонента включает индекс палитры и первый row-major пиксель. Для компонента хранить
только alpha-маску локального bbox; прозрачность исходника учитывать. При одинаковом входе сцена,
IDs, порядок слоёв и digest должны совпадать.

## Rendering и stitch-style assignments

`before` — нормализованное изображение на физическом холсте. Создать `after` как его копию. В
порядке `z_order` для каждого видимого слоя пересекать bbox слоя с crop, рендерить лишь это
пересечение, затем композировать его поверх `after`. Пиксели снаружи crop, вне маски или без
активного слоя остаются равны `before`. Не создавать полноразмерный stitch буфер на каждый слой,
если это не требуется старым ядром.

Для слоя эффективный `LayerAssignment` преобразуется в существующие engine параметры:
`thread_width_mm` и `max_stitch_length_mm` умножаются на `px_per_mm`; плотность сохраняет
существующий диапазон 0.5..2.0. Thread ID разрешается существующим каталогом/палитрой. Поддержать
`auto`, `short_45`, `satin`, `tatami`, `chevron` и `cross_stroke_satin`; последний использует
существующий satin sampler. `cross_stitch` остаётся внутренней деталью и не появляется как
пользовательская опция. Материал, текстура, underlay и quality валидируются существующими
enum/физическим ядром W1–W8; не дублировать физические формулы в UI.

## UI: `[ Простой | Профи ]`, split, crop и zoom

Все элементы — стандартный `tkinter`; новые внешние UI/image зависимости не добавлять.
Переключатель режима сохраняет модель и видимые значения.

- Общий preview: aligned before/after с перетаскиваемым вертикальным divider. Оба изображения
  используют один zoom и pan; подписи показывают стороны сравнения.
- Выбор crop, движение divider и pan — разные явные interaction states. Drag координаты
  переводятся через общий transform `canvas = offset + patch_px * zoom`, затем обратно в patch
  pixels; результат округлять к целым пикселям и clamp к холсту.
- Crop хранить только как half-open `RegionCrop` в координатах patch pixels. Нулевую область не
  принимать; сброс crop задаёт `None`.
- `100%`/`1:1` означает ровно один output pixel на один Tk Canvas unit. В этом режиме не вызывать
  `PhotoImage.zoom()`/`subsample()` для preview. Масштабирование fit не меняет координаты crop.
- Простой режим: четыре существующие texture presets (`silky`, `plush`, `heavy`, `macro_relief`),
  четыре материала (`polyester`, `rayon`, `cotton`, `metallic`), ширина/высота пялец в mm, DPI и
  вычисляемый `px_per_mm`. Ровно два основных stitch-slider: ширина нити в mm и плотность.
  Цветовая палитра/файл/crop не добавляют третьего stitch-slider.
- Профи: список слоёв, порядок/видимость, исходный цвет, выбранный слой и override полей fill
  style, angle, width mm, max length mm, density, material, texture, underlay, quality и thread
  ID. Для каждого поля доступно явное наследование от Simple/global профиля.
- Изменения UI создают новый immutable snapshot запроса. Все вызовы Tk выполняются только в UI
  thread.

## Модульный раскол и совместимость

`engine.py` и `app.py` остаются тонкими фасадами на прежних import paths. Публичные сигнатуры,
CLI/node envelopes, legacy filenames и JSON не меняются. `app.Application._request()` продолжает
собирать только RenderRequest v1. Studio получает отдельный builder и validator. `app.main()`
остаётся точкой запуска; новый Studio UI открывается без побочных эффектов импорта. Сохранить
возможность использовать legacy `Application` и её `_request()`.

На момент ревью `engine.py` около 250 строк, `app.py` около 246, `params.py` около 248,
`gui_canvas.py` около 236. Каждый изменяемый Python файл в каждой волне должен закончить не более
чем 250 строками; строка — не более 100 колонок, функция — не более 40 строк. `params.py` не
менять. Сохранять `NODE` IDs; `contracts/REGISTRY.json` оставить без изменений.

## Порядок волн S1–S17 (только после W1–W8)

Каждая волна имеет не более двух явных файлов; `MAP.md` — автоматический спутник DetProf, не
повод добавлять третью ручную задачу. После каждой волны обновить MAP предусмотренным механизмом
и запустить `python -m detprof run`. Любой RED — стоп: исправить текущую волну и повторить gate;
не переходить вперёд.

1. **S1** — `src/engine_pipeline.py`, `src/engine.py`: вынести pipeline helpers; `engine.py`
   оставить фасадом без смены результата.
2. **S2** — `src/engine_io.py`, `src/engine.py`: вынести загрузку, сериализацию/запись и request
   I/O; сохранить старые импорты/сигнатуры.
3. **S3** — `src/engine_selftest.py`, `src/engine.py`: вынести self-test; сохранить фасад,
   `run(data)` и passthrough для чужого node envelope.
4. **S4** — `src/studio_model.py`, `src/studio_request.py`: ввести модели, `DisabledFeature`,
   отдельный строгий StudioRequest validator.
5. **S5** — `src/studio_scale.py`, `src/studio_model.py`: физические единицы, half-up размеры,
   bounds до allocation, SVG-unit normalization и post-transform degeneracy diagnostics.
6. **S6** — `src/studio_scene.py`, `src/studio_scale.py`: SVG fill/stroke layers, paint order,
   стабильные IDs и отключённые features.
7. **S7** — `src/studio_raster.py`, `src/studio_scene.py`: квантизация, deterministic 4-connected
   components и bbox-local masks.
8. **S8** — `src/studio_stitches.py`, `src/studio_render.py`: mapping per-layer assignments,
   mm-to-px, satin sampler и crop-only compositing.
9. **S9** — `src/engine_studio.py`, `src/engine.py`: внутренний Studio entry point через
   совместимый engine facade.
10. **S10** — `src/studio_canvas.py`, `src/gui_canvas.py`: split divider, crop/pan states, точные
   transforms/100%, сохранить старые imports.
11. **S11** — `src/studio_controls.py`, `src/studio_app.py`: mode switch и Simple controls с
   двумя stitch sliders.
12. **S12** — `src/studio_layers.py`, `src/studio_controls.py`: Pro layer editor, field overrides
   и наследование global профиля.
13. **S13** — `src/studio_controller.py`, `src/studio_app.py`: фоновые jobs, отмена/устаревший
   результат, очередь и UI-thread polling.
14. **S14** — `src/app.py`, `src/studio_app.py`: legacy facade, `Application._request()` и
   отдельный Studio request builder/launch.
15. **S15** — `tests/test_studio_scale.py`, `tests/test_studio_scene.py`: единицы, лимиты,
   degeneracy, stable SVG/raster scene и IDs.
16. **S16** — `tests/test_studio_render.py`, `tests/test_studio_ui.py`: crop compositing,
   per-layer settings, strict request и mode controls.
17. **S17** — `tests/test_studio_canvas.py`, `tests/test_studio_layers.py`:
   transforms/split/crop/1:1 и inheritance/override round-trip.

## Приёмка после S17

1. `python -m unittest discover -s tests` проходит полностью.
2. Все семь прежних E2E-хешей совпадают с исходными; legacy result JSON, `before.png`,
   `after.png` и node passthrough совместимы.
3. Проверены физический масштаб, bounds до allocation, SVG units, сохранение малого ненулевого
   пути и диагностика настоящего degeneracy.
4. Crop ограничен холстом; вне crop after побайтно/пиксельно равен before; `1:1` сохраняет
   соответствие пикселей и Canvas units.
5. SVG paint order и детерминированные raster IDs воспроизводятся; назначения слоя применяются
   независимо, inherit сбрасывает override.
6. Ни одна волна не обходит DetProf RED; файлы, строки, функции и лимит двух явных файлов
   проверены после каждой волны.
