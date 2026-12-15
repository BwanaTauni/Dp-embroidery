"""Узлы движка Chevron Stitch Renderer: по одному шагу на файл.

Основные функции узлов типизированы; для стенда у каждого узла есть
единый приём и выдача run(data: bytes) -> bytes (ровный JSON, UTF-8, LF).
Стенд гоняет все файлы src/nodes/*.py одной цепочкой, поэтому метка
пакета тоже даёт run: это шаг-пропуск (данные чужих узлов идут как есть).
"""


def run(data):
    """Пропуск цепочки стенда: данные чужих узлов возвращаются без изменений."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("nodes: ждётся bytes")
    return bytes(data)
