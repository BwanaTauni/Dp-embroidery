"""Командная строка без экрана: python -m src.cli <заявка.json> [папка].

Запуск: python -m src.cli request.json [base]. Заявка — JSON-файл RenderRequest
v1; base — папка, от которой считаются input и output (по умолчанию текущая).
Движок пишет <output>/before.png, <output>/after.png, <output>/result.json.

Итог в stdout — одна строка готовности по-русски: «Готово: ...». Ошибки —
короткая строка по-русски и код выхода из ошибки (0/2/3/4): 2 — файл не
найден/не читается/чужой формат/неверный запуск, 3 — данные изображения,
4 — неверная заявка.

Без аргументов заявка читается из stdin, результат JSON печатается в stdout,
файлы результата записываются во временный каталог. Путь input — от текущего
каталога. При прямом запуске корень пакета добавляется в sys.path.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.errors import EXIT_OK, ChevronError, exit_code_for
import src.engine as engine
import src.textio as tio

USAGE = "запуск: python -m src.cli <заявка.json> [папка]"


def _stdin_request():
    """Прочитать заявку из stdin и вернуть результат без временных путей."""
    request = tio.parse_json(sys.stdin.read())
    normalized = engine.params.validate_request(request)
    with tempfile.TemporaryDirectory() as tmp:
        local = dict(request, output=tmp)
        result = engine.render_request(local)
    result["output"] = normalized["output"]
    return result


def main(argv=None):
    """Точка входа: argv (без имени программы) -> код выхода."""
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if not args:
            sys.stdout.write(tio.dump_json(_stdin_request()))
            return EXIT_OK
        if len(args) > 2:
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
                codes = [main(["a", "b", "c"]), main(["нет.json"]),
                         main(["bad.json"]), main(["req.json"])]
                saved_stdin = sys.stdin
                try:
                    sys.stdin = io.StringIO(json.dumps(req))
                    codes.append(main([]))
                finally:
                    sys.stdin = saved_stdin
            files = sorted(p.name for p in (tmp / "out").iterdir())
        finally:
            os.chdir(old)
        checks = [
            codes == [2, 2, 3, 0, 0],
            files == ["after.png", "before.png", "result.json"],
            "Готово" in buf.getvalue() and "цветов 2" in buf.getvalue(),
        ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка cli: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(main())
