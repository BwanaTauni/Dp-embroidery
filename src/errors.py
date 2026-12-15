"""Ошибки движка и русские сообщения для пользователя."""

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_INPUT = 3
EXIT_INTERNAL = 4
EXIT_SUCCESS = EXIT_OK
EXIT_INVALID = EXIT_USAGE
EXIT_OUTPUT = EXIT_INTERNAL
EXIT_CODES = {"ok": EXIT_OK, "usage": EXIT_USAGE,
              "input": EXIT_INPUT, "internal": EXIT_INTERNAL}

_MESSAGES = {
    "invalid_request": "Неверный запрос.",
    "invalid_argument": "Неверный аргумент.",
    "invalid_params": "Неверные параметры.",
    "invalid_style": "Неверные параметры стиля.",
    "invalid_color": "Неверный цвет.",
    "invalid_size": "Неверный размер изображения.",
    "invalid_json": "Неверный JSON.",
    "unsupported_format": "Неподдерживаемый формат изображения.",
    "invalid_image": "Повреждённое изображение.",
    "input_not_found": "Входной файл не найден.",
    "input_read": "Не удалось прочитать входной файл.",
    "output_write": "Не удалось записать результат.",
    "internal": "Внутренняя ошибка.",
    "unknown": "Неизвестная ошибка.",
}
_ALIASES = {
    "E_USAGE": "invalid_request", "E_INVALID": "invalid_request",
    "E_PARAMS": "invalid_params", "E_STYLE": "invalid_style",
    "E_COLOR": "invalid_color", "E_SIZE": "invalid_size",
    "E_JSON": "invalid_json", "E_FORMAT": "unsupported_format",
    "E_IMAGE": "invalid_image", "E_INPUT": "input_read",
    "E_NOT_FOUND": "input_not_found", "E_OUTPUT": "output_write",
    "E_INTERNAL": "internal",
}
RU_ERROR_MAP = dict(_MESSAGES)
RU_ERROR_MAP.update({key: _MESSAGES[value] for key, value in _ALIASES.items()})
RU_ERROR_MAP.update({
    EXIT_USAGE: "Неверный запрос или параметры.",
    EXIT_INPUT: "Не удалось прочитать или разобрать входной файл.",
    EXIT_INTERNAL: "Не удалось записать результат или произошла внутренняя ошибка.",
})
ERROR_MAP = RU_ERROR_MAP
ERROR_MESSAGES = RU_ERROR_MAP
RU_ERRORS = RU_ERROR_MAP

_INPUT = {"unsupported_format", "invalid_image", "input_not_found", "input_read"}
_INTERNAL = {"output_write", "internal", "unknown"}


def error_message(code: str | int) -> str:
    """Вернуть русское сообщение; неизвестный текст оставить как есть."""
    return RU_ERROR_MAP.get(code, str(code))


def exit_code_for(code: str | int) -> int:
    """Сопоставить код ошибки с кодом выхода программы."""
    if isinstance(code, int):
        return code if code in (EXIT_USAGE, EXIT_INPUT, EXIT_INTERNAL) else EXIT_USAGE
    key = _ALIASES.get(code, code)
    if key in _INPUT:
        return EXIT_INPUT
    if key in _INTERNAL:
        return EXIT_INTERNAL
    return EXIT_USAGE


def _parse_args(args, code, message, exit_code):
    if len(args) > 2:
        raise TypeError("ChevronError принимает не более двух позиционных аргументов")
    if args:
        first = args[0]
        if code is None and (isinstance(first, int) or
                             isinstance(first, str) and first in RU_ERROR_MAP):
            code = first
            if len(args) == 2 and message is None:
                message = args[1]
        elif message is None:
            message = first
            if len(args) == 2 and exit_code is None and isinstance(args[1], int):
                exit_code = args[1]
    if code is None:
        valid = (EXIT_USAGE, EXIT_INPUT, EXIT_INTERNAL)
        code = exit_code if exit_code in valid else "invalid_request"
    return code, message, exit_code


class ChevronError(Exception):
    """Ошибка с кодом выхода и сообщением по-русски."""

    def __init__(self, *args, code=None, message=None, exit_code=None, detail=None):
        code, message, exit_code = _parse_args(args, code, message, exit_code)
        if isinstance(code, str) and code not in RU_ERROR_MAP:
            raise ChevronError("invalid_request", detail="Неизвестный код ошибки.")
        if type(code) is int and code not in (EXIT_USAGE, EXIT_INPUT, EXIT_INTERNAL):
            raise ChevronError("invalid_request", detail="Неизвестный код ошибки.")
        if message is not None and (not isinstance(message, str) or not message.strip()):
            raise ChevronError("invalid_request", detail="Сообщение ошибки не должно быть пустым.")
        self.code = code
        self.exit_code = exit_code if exit_code is not None else exit_code_for(code)
        if self.exit_code not in (EXIT_USAGE, EXIT_INPUT, EXIT_INTERNAL):
            raise ValueError("Код выхода ошибки должен быть 2, 3 или 4")
        self.message = message if message is not None else error_message(code)
        if detail is not None and str(detail):
            self.message = f"{self.message} {detail}"
        self.detail = detail
        super().__init__(self.message)


__all__ = ["ChevronError", "EXIT_OK", "EXIT_USAGE", "EXIT_INPUT", "EXIT_INTERNAL",
           "EXIT_SUCCESS", "EXIT_INVALID", "EXIT_OUTPUT", "EXIT_CODES", "RU_ERROR_MAP",
           "ERROR_MAP", "ERROR_MESSAGES", "RU_ERRORS", "error_message", "exit_code_for"]
