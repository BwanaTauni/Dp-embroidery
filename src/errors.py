"""Ошибки движка Chevron Stitch Renderer: ChevronError, русские тексты, коды выхода.

Коды выхода (одинаковые для движка и командной строки):
  0 — успех;
  2 — ошибка входа: файл не найден, не читается, неизвестный формат;
  3 — ошибка данных: повреждённый файл изображения или данных;
  4 — ошибка параметров заявки.

Вид ошибки (kind) — короткое имя вида «группа.что»; группа задаёт код выхода.
Текст для человека всегда по-русски и начинается с устойчивого начала вида:
«файл не найден: a.png», «неверная заявка: colors=0».
"""

EXIT_OK = 0
EXIT_INPUT = 2
EXIT_DATA = 3
EXIT_PARAMS = 4
EXIT_CODES = (EXIT_OK, EXIT_INPUT, EXIT_DATA, EXIT_PARAMS)

# Вид ошибки -> (код выхода, русский текст). Порядок словаря — порядок групп.
KINDS = {
    "input.missing": (EXIT_INPUT, "файл не найден"),
    "input.unreadable": (EXIT_INPUT, "файл не читается"),
    "input.write": (EXIT_INPUT, "файл не записывается"),
    "input.format": (EXIT_INPUT, "неизвестный формат файла"),
    "input.usage": (EXIT_INPUT, "неверная команда запуска"),
    "data.corrupt": (EXIT_DATA, "повреждённый файл изображения"),
    "data.unsupported": (EXIT_DATA, "неподдерживаемый вариант изображения"),
    "data.empty": (EXIT_DATA, "пустое изображение"),
    "data.size": (EXIT_DATA, "недопустимый размер изображения"),
    "data.json": (EXIT_DATA, "данные нельзя прочитать или записать как JSON"),
    "params.invalid": (EXIT_PARAMS, "неверная заявка"),
    "params.range": (EXIT_PARAMS, "значение вне допустимых границ"),
    "params.unknown": (EXIT_PARAMS, "неизвестный параметр"),
    "params.style": (EXIT_PARAMS, "неизвестный параметр стиля"),
}


class ChevronError(Exception):
    """Ошибка движка: вид (kind), код выхода и русский текст для человека."""

    def __init__(self, kind, detail=""):
        if kind not in KINDS:
            raise ValueError(f"неизвестный вид ошибки: {kind!r}")
        self.kind = kind
        self.exit_code, self.title = KINDS[kind]
        self.detail = str(detail) if detail else ""
        self.message = f"{self.title}: {self.detail}" if self.detail else self.title
        super().__init__(self.message)

    def __str__(self):
        return self.message


def exit_code_for(exc):
    """Код выхода для исключения: ChevronError — свой, ввод-вывод — 2, прочее — 3."""
    if isinstance(exc, ChevronError):
        return exc.exit_code
    if isinstance(exc, OSError):
        return EXIT_INPUT
    return EXIT_DATA


def _unknown_kind_fails():
    """Неизвестный вид ошибки — это ошибка программиста, а не тихий пропуск."""
    try:
        ChevronError("нет.такого")
    except ValueError:
        return True
    return False


def selftest():
    """Самопроверка: коды, русские тексты, вид ошибки. -> 0 или 20."""
    err = ChevronError("input.missing", "a.png")
    checks = [
        EXIT_CODES == (0, 2, 3, 4),
        len(KINDS) == 14,
        all(ru and code in (EXIT_INPUT, EXIT_DATA, EXIT_PARAMS)
            for code, ru in KINDS.values()),
        isinstance(err, Exception) and err.exit_code == EXIT_INPUT,
        str(err) == "файл не найден: a.png",
        err.title == "файл не найден" and err.detail == "a.png",
        ChevronError("params.range").message == "значение вне допустимых границ",
        ChevronError("params.range").detail == "",
        exit_code_for(err) == EXIT_INPUT,
        exit_code_for(FileNotFoundError("x")) == EXIT_INPUT,
        exit_code_for(RuntimeError("x")) == EXIT_DATA,
        _unknown_kind_fails(),
    ]
    ok = sum(1 for c in checks if c)
    print(f"самопроверка errors: {ok}/{len(checks)}")
    return EXIT_OK if ok == len(checks) else 20


if __name__ == "__main__":
    raise SystemExit(selftest())
