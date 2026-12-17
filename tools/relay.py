"""Поиск текущей хроники без служебного файла привязки."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def init(root=ROOT):
    """Вернуть явно выбранный каталог хроники; соседние каталоги не менять."""
    root = Path(root).resolve()
    if root != ROOT:
        raise ValueError('Недопустимый корень хроники')
    base = root / 'docs' / 'relay'
    folder = base / 'Halenan-Utu'
    if folder.is_symlink() or not folder.is_dir() or folder.resolve().parent != base.resolve():
        raise FileNotFoundError('Каталог текущей хроники отсутствует или недопустим')
    return folder


def main():
    parser = argparse.ArgumentParser(description='Хроника текущей ветки')
    parser.add_argument('command', choices=['init'])
    parser.parse_args()
    print(init().relative_to(ROOT))


if __name__ == '__main__':
    main()
