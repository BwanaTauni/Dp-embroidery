"""Создание отдельной хроники для ветки: python -m tools.relay init."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent


def _branch(root):
    """Получить имя текущей ветки без вызова оболочки."""
    result = subprocess.run(['git', 'branch', '--show-current'], cwd=root,
                            text=True, capture_output=True, check=True)
    branch = result.stdout.strip()
    if not branch:
        raise ValueError('Для хроники нужна текущая ветка')
    return branch


def _read_json(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def _write_json(path, value):
    """Атомарно заменить только файл привязки текущего рабочего дерева."""
    tmp = path.with_name(path.name + '.tmp')
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                       encoding='utf-8', newline='\n')
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _lock(path):
    """Блокировка назначения без перезаписи другой сессии."""
    for _ in range(200):
        try:
            return os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            time.sleep(.025)
    raise TimeoutError('Хроника занята другим процессом')


def _words(root, branch):
    """Сначала слова действующей пломбы, затем детерминированный перебор словаря."""
    lexicon = _read_json(root / 'detprof' / 'eve_lexicon.json')
    systems, ships = lexicon['systems'], lexicon['ships']
    seal = _read_json(root / 'SEALS.json', {}).get('seal_id', '')
    parts = seal.split(' - ')
    if len(parts) == 3:
        yield parts[1], parts[2]
    seed = int.from_bytes(hashlib.sha256(branch.encode('utf-8')).digest()[:8], 'big')
    count = len(systems) * len(ships)
    for i in range(count):
        number = (seed + i) % count
        yield systems[number // len(ships)], ships[number % len(ships)]


def _path(base, name):
    """Безопасная папка на один уровень ниже docs/relay."""
    if not re.fullmatch(r'[A-Za-z0-9]+-[A-Za-z0-9]+', name):
        raise ValueError('Недопустимое имя хроники')
    result = base / name
    if result.is_symlink() or result.resolve().parent != base.resolve():
        raise ValueError('Недопустимая ссылка в пути хроники')
    return result


def _allocate(root, branch):
    """Создать только новую свободную папку; соседние папки не изменять."""
    base = root / 'docs' / 'relay'
    base.mkdir(parents=True, exist_ok=True)
    for system, ship in _words(root, branch):
        name = system + '-' + ship
        try:
            folder = _path(base, name)
        except ValueError:
            continue
        try:
            folder.mkdir()
            return name
        except FileExistsError:
            continue
    raise RuntimeError('Свободные имена хроники закончились')


def _scaffold(folder, branch):
    """Создать каркас только в новой папке, не переписывая существующие записи."""
    (folder / 'artifacts').mkdir(exist_ok=True)
    relay = ('# Хроника работы\n\n## META\n\nВетка: ' + branch +
             '\n\n## FILE_MAP\n\n## DIFFS\n\n## BENCH\n\n## NEXT_PROMPT\n\n## ATTACH\n')
    journal = '# Журнал работы\n\nСоздана отдельная хроника этой ветки.\n'
    for filename, text in (('RELAY.md', relay), ('JOURNAL.md', journal)):
        path = folder / filename
        with path.open('x', encoding='utf-8', newline='\n') as handle:
            handle.write(text)


def init(root=ROOT, branch=None):
    """Найти или безопасно создать хронику и сохранить привязку к ветке."""
    root = Path(root).resolve()
    if not root.is_relative_to(ROOT):
        raise ValueError('Путь должен находиться в рабочей папке')
    branch = branch or _branch(root)
    local = root / '.detprof'
    local.mkdir(parents=True, exist_ok=True)
    state, lock = local / 'session_relay.json', local / 'session_relay.lock'
    fd = _lock(lock)
    try:
        mapping = _read_json(state, {})
        if not isinstance(mapping, dict):
            raise ValueError('Файл привязок повреждён')
        base = root / 'docs' / 'relay'
        if branch in mapping:
            folder = _path(base, mapping[branch])
            if not folder.is_dir():
                raise FileNotFoundError('Привязанная папка хроники отсутствует')
            return folder
        name = _allocate(root, branch)
        folder = _path(base, name)
        _scaffold(folder, branch)
        mapping[branch] = name
        _write_json(state, mapping)
        return folder
    finally:
        os.close(fd)
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description='Хроника текущей ветки')
    parser.add_argument('command', choices=['init'])
    args = parser.parse_args()
    if args.command == 'init':
        print(init().relative_to(ROOT))


if __name__ == '__main__':
    main()
