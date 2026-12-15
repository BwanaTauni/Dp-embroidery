"""Командная строка без экрана: python -m src.cli <заявка.json> [папка].

Запуск: python -m src.cli request.json [base]. Заявка — JSON-файл RenderRequest
v1; base — папка, от которой считаются input и output (по умолчанию текущая).
Движок пишет <output>/before.png, <output>/after.png, <output>/result.json.

Итог в stdout — одна строка готовности по-русски: «Готово: ...». Ошибки —
короткая строка по-русски и код выхода из ошибки (0/2/3/4): 2 — файл не
найден/не читается/чужой формат/неверный запуск, 3 — данные изображения,
4 — неверная заявка.

Разбор аргументов: main(argv) -> код выхода. Аргументов нет или больше двух
— input.usage. Заявка читается как JSON (битый JSON — data.json).
"""
from __future__ import annotations

import sys

from src.errors import EXIT_OK, ChevronError, exit_code_for
import src.engine as engine
import src.textio as tio

USAGE = "запуск: python -m src.cli <заявка.json> [папка]"


def main(argv=None):
    """Точка входа: argv (без имени программы) -> код выхода."""
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if not 1 <= len(args) <= 2:
            raise ChevronError("input.usage", USAGE)
        req_path = args[0]
        base = args[1] if len(args) == 2 else "."
        request = tio.load_json(req_path)
        result = engine.render_request(request, base)
        print(f"Готово: {result['after']['file']} и {result['before']['file']}, "
              f"цветов {len(result['palette'])}, ниток {len(result['threads'])}")
        return EXIT_OK
    except ChevronError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except Exception as exc:  # noqa: BLE001 — любой сбой не должен прятаться
        print(f"сбой: {exc}", file=sys.stderr)
        return exit_code_for(exc)


def selftest():
    """Самопроверка: неверный запуск, нет файла, битый JSON, полный прогон."""
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path
    ppm = b"P6\n2 1\n255\n" + bytes([10, 20, 30, 200, 100, 50])
    req = {"version": 1, "input": "in.ppm", "output": "out",
           "width": 6, "height": 6, "colors": 2, "fit": "stretch"}
    buf, old = io.StringIO(), os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "in.ppm").write_bytes(ppm)
        (tmp / "req.json").write_text(json.dumps(req), encoding="utf-8")
        (tmp / "bad.json").write_text("{не json", encoding="utf-8")
        os.chdir(tmp)
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                codes = [main([]), main(["a", "b", "c"]), main(["нет.json"]),
                         main(["bad.json"]), main(["req.json"])]
            files = sorted(p.name for p in (tmp / "out").iterdir())
        finally:
            os.chdir(old)
        checks = [
            codes == [2, 2, 2, 3, 0],
            files == ["after.png", "before.png", "result.json"],
            "Готово" in buf.getvalue() and "цветов 2" in buf.getvalue(),
        ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка cli: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(main())
