"""Окно приложения; стандартный ввод сохранён для проверки сборки."""
import io
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    if sys.stdin is not None and not sys.stdin.isatty():
        data = sys.stdin.read()
        if data.strip():
            import src.cli as cli
            sys.stdin = io.StringIO(data)
            return cli.main([])
    try:
        import src.app as app
        app.main()
        return 0
    except Exception as exc:
        print(f'Не удалось открыть окно: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
