# Machine relay: Commercial Studio UI & Per-Layer Scene

## META

- Repository: `BwanaTauni/Dp-embroidery`.
- Work only on `arena/954e3bbd-dp-embroidery`; do not switch or rename it.
- Review base: `309ccbc37cc13e935c301ff63c9abddce6d02adf`.
- Session folder selected by `python -m tools.relay init`:
  `docs/relay/Halenan-Utu`.
- This relay is a design prompt, not evidence that S1–S17 ran.

## START GATE

Do not start S1 until W1–W8 have landed in this branch and their own gates
are GREEN. Confirm that state from Git and the W1–W8 records; do not guess,
recreate, amend, or modify W1–W8 as part of this milestone. If W1–W8 are
missing or RED, stop and report the dependency.

## MISSION

Build the internal Studio model and standard-library `tkinter` UI for physical
patch sizing, per-layer stitch assignments, before/after split comparison,
interactive crop selection, and exact 100% preview. Maintain all old node,
engine, app, RenderRequest v1, and output contracts.

## HARD CONSTRAINTS

1. Preserve `engine.pipeline()`, `load_input`, `render_request`, `run(data)`,
   `app.Application`, `Application._request()`, and `app.main()` import paths.
2. Keep `NODE` IDs, CLI/node envelopes, legacy result formats and seven E2E
   hashes unchanged. Do not edit `contracts/REGISTRY.json` or `params.py`.
3. `params.validate_request()` stays strict. Validate Studio-only fields with
   an independent strict StudioRequest validator; never smuggle them into v1.
4. Use standard-library `tkinter`. Do not add UI/image dependencies or alter
   the physics core delivered by W1–W8.
5. Each wave changes at most two explicit files. Keep each changed Python file
   at most 250 lines, every line at most 100 columns, each function at most
   40 lines. Keep `MAP.md` synchronized by the DetProf satellite mechanism.
6. After each wave run `python -m detprof run`. RED means stop, fix that wave,
   rerun its checks, and do not start the next wave.

## REQUIRED INTERNAL MODEL

Implement immutable Studio-only value objects with these fields:

```text
PhysicalScale(patch_width_mm, patch_height_mm, dpi, px_per_mm,
              width_px, height_px)
RegionCrop(x0, y0, x1, y1)                 # half-open patch pixels
LayerMask(x0, y0, width, height, alpha)    # local bbox, row-major uint8 bytes
LayerAssignment(fill_style, angle_deg, thread_width_mm,
                max_stitch_length_mm, density, texture_preset,
                thread_material, underlay, quality, thread_id)
SceneLayer(id, name, kind, z_order, source_color, source_geometry,
           mask, assignment, visible=True)
DisabledFeature(id, source_item_index, role, reason)
StudioScene(scale, layers, source_kind, source_digest, crop,
            disabled_features=())
```

`crop=None` means the full patch. Otherwise require
`0 <= x0 < x1 <= width_px` and `0 <= y0 < y1 <= height_px`. `alpha` has
exactly `width * height` bytes. Keep layer masks local to their bounding box.
Store complete effective assignments on layers; keep partial field overrides
in a separate map keyed by stable layer ID. Missing override fields inherit
the global Simple assignment.

## PHYSICAL SCALE AND SCENE RULES

- Compute `px_per_mm = dpi / 25.4`.
- Compute positive integer output dimensions using half-up rounding:
  `max(1, floor(mm * px_per_mm + 0.5))`.
- Reject bool, non-finite and non-positive physical values. Before any image
  allocation enforce current `MAX_SIDE` and `MAX_PIXELS` limits.
- Convert thread width and max stitch length from mm with the same factor.
- Normalize SVG absolute units before calling the old parser: `mm`, `cm`,
  `in`, `pt`, `pc`, `px` (96 CSS px/in). Use `viewBox` for geometry mapping;
  reject ambiguous relative dimensions without a usable `viewBox`.
- Preserve aspect ratio by default. `stretch` is explicit; crop/cover is
  explicit and never silently distorts geometry.
- Degenerate filtering occurs after transform to patch pixels. Remove duplicate
  adjacent points; disable fills only for fewer than three distinct points or
  zero area within numeric tolerance; disable strokes only for zero length.
  Never discard a small but non-zero feature by an arbitrary pixel cutoff.
  Keep each disabled feature's stable ID and reason.
- SVG: make separate fill/stroke layers per parsed shape; preserve paint order.
  Derive IDs from drawing-item index, role/kind and canonical geometry digest.
- Raster: deterministic quantization followed by deterministic 4-connected
  components; IDs include palette index and first row-major pixel. Store local
  bbox alpha masks. Same source/settings must yield identical IDs and order.

## RENDER AND UI RULES

- Build `before` at patch size; initialize `after` as a copy of `before`.
- For each visible layer in `z_order`, render only mask-bbox intersection with
  crop, then composite over `after`. Outside crop and untouched pixels stay
  equal to `before`.
- Convert physical assignment widths/lengths to px only at the renderer
  boundary. Preserve density range 0.5..2.0 and use the existing catalog for
  `thread_id`.
- Support `auto`, `short_45`, `satin`, `tatami`, `chevron`, and
  `cross_stroke_satin`. The latter uses existing satin sampling. Keep
  `cross_stitch` internal; never expose it as a selectable style.
- UI has `[ Простой | Профи ]`. Simple: four existing texture presets
  (`silky`, `plush`, `heavy`, `macro_relief`), four materials
  (`polyester`, `rayon`, `cotton`, `metallic`), patch width/height mm, DPI,
  derived read-only `px_per_mm`, and exactly two primary stitch sliders:
  thread width mm and density.
- Pro: layer list, paint order/visibility, source color, selected-layer
  assignment controls for fill style, angle, width mm, max length mm, density,
  material, texture, underlay, quality, and thread ID. Each field can inherit
  from the global assignment.
- Compare before/after with a draggable divider and one shared transform.
  Divider, crop drag, and pan are distinct interaction states. Convert canvas
  events through `canvas = offset + patch_px * zoom`, round/clamp to patch
  pixel bounds, and store crop only as half-open `RegionCrop`.
- At `100%`/`1:1`, one output pixel is one Tk Canvas unit. Do not resample the
  preview in this mode. Fit zoom must not alter crop coordinates.
- Workers receive immutable request snapshots. Worker threads never call Tk;
  deliver results via queue/`after`, ignore stale generation IDs, and clean up
  temporary outputs on cancellation/close.

## COMPATIBILITY ARCHITECTURE

Keep `src/engine.py` as the old public facade and move private implementations
to helper modules. Keep `src/app.py` as the legacy public facade; its
`Application._request()` remains RenderRequest v1. Add Studio request building
and the Studio window in separate modules. Keep import-time GUI side effects
out. `app.main()` remains the launch entry point and can delegate to Studio;
legacy `Application` remains importable and usable. Do not change
`src/__main__.py` unless a later approved wave proves it necessary.

## WAVE-BY-WAVE EXECUTION

For every S-wave: edit only the listed pair, run the narrowest relevant
existing/self-test checks, inspect line/function caps, synchronize `MAP.md`
using the normal DetProf satellite rule, then run `python -m detprof run`.
Stop on RED. Do not batch waves or add unlisted files. If DetProf's hard file
counter includes `MAP.md`, honor that counter and split work before proceeding.

### S1 — `src/engine_pipeline.py`, `src/engine.py`
Extract pure pipeline helpers; keep old facade imports and exact legacy
pipeline output. Check old engine/node tests and compatibility imports.

### S2 — `src/engine_io.py`, `src/engine.py`
Extract input loading, output writing, digest and request I/O. Keep
`load_input()` and `render_request()` signatures and filenames/results.
Run engine I/O tests and `test_stitch_controls` compatibility checks.

### S3 — `src/engine_selftest.py`, `src/engine.py`
Move self-test implementation while retaining the facade and `run(data)`.
Check all node envelopes, malformed-input behavior and passthrough semantics.

### S4 — `src/studio_model.py`, `src/studio_request.py`
Add the models above and a versioned strict validator with unknown-key/type/
enum rejection. Prove legacy `params.validate_request()` is untouched.

### S5 — `src/studio_scale.py`, `src/studio_model.py`
Implement unit conversions, half-up dimensions, preallocation limits, SVG unit
normalization and post-transform disabled-feature diagnostics. Reject invalid
scale before allocating any raster.

### S6 — `src/studio_scene.py`, `src/studio_scale.py`
Build ordered SVG fill/stroke layers, canonical stable IDs and degeneracy
records. Verify small non-zero paths remain enabled and disabled paths have
stable ID plus reason.

### S7 — `src/studio_raster.py`, `src/studio_scene.py`
Build deterministic palette components and bbox-local alpha masks. Verify
4-connectivity, stable order/IDs and transparent input handling.

### S8 — `src/studio_stitches.py`, `src/studio_render.py`
Map full per-layer assignments to current engine parameters. Convert mm to px
once, use existing satin sampling for `cross_stroke_satin`, and composite only
crop intersections over a copy of `before`.

### S9 — `src/engine_studio.py`, `src/engine.py`
Add internal Studio render entry point behind the engine facade. Verify no
Studio fields enter RenderRequest v1 and all old entry points still resolve.

### S10 — `src/studio_canvas.py`, `src/gui_canvas.py`
Add shared before/after split, divider drag, crop/pan modes, exact inverse
transforms and true 1:1. Preserve existing canvas imports and old callers.

### S11 — `src/studio_controls.py`, `src/studio_app.py`
Add `[ Простой | Профи ]` shell and Simple controls. Verify four presets,
four materials, mm/DPI/derived px-per-mm and exactly two stitch sliders.

### S12 — `src/studio_layers.py`, `src/studio_controls.py`
Add Pro layer list and per-field overrides. Verify each field inherits/reset
from global values; stable layer IDs preserve applicable overrides.

### S13 — `src/studio_controller.py`, `src/studio_app.py`
Add immutable job snapshots, worker queue, cancellation/stale-result guards,
UI-thread polling and cleanup. Verify no worker invokes Tk APIs.

### S14 — `src/app.py`, `src/studio_app.py`
Finalize legacy facade and Studio request builder/launch delegation. Retain
`Application`, `_request()`, `main()` and all legacy request keys/behavior.
Run the existing seven-hash and app request compatibility tests.

### S15 — `tests/test_studio_scale.py`, `tests/test_studio_scene.py`
Add scale/bounds/units/degeneracy and deterministic SVG/raster scene tests.

### S16 — `tests/test_studio_render.py`, `tests/test_studio_ui.py`
Add crop-only compositing, per-layer mapping, strict Studio request and Simple/
Pro control tests. UI tests must not require a physical display.

### S17 — `tests/test_studio_canvas.py`, `tests/test_studio_layers.py`
Add split/crop/pan transform, clamp, 1:1 and inheritance/override tests.

## FINAL ACCEPTANCE

After S17 run `python -m unittest discover -s tests`, then verify all seven
pre-existing E2E hashes without updating fixtures. Confirm legacy result JSON,
PNG names, node passthrough and public imports; verify pixels outside crop are
unchanged, physical limits precede allocation, stable IDs repeat, assignments
are independent, and the entire history contains no DetProf RED.
