"""Разбор простых CSS-классов и усреднение цветов градиентов SVG."""
import re

from src.errors import ChevronError


def _tag(el):
    return el.tag.rsplit('}', 1)[-1] if isinstance(el.tag, str) else ''


def declarations(text):
    """Свойства из списка объявлений CSS."""
    out = {}
    for part in text.split(';'):
        key, sep, value = part.partition(':')
        if sep:
            out[key.strip()] = value.strip()
    return out


def classes(root):
    """Собрать простые правила вида .class { property: value }."""
    result = {}
    for el in root.iter():
        if _tag(el) != 'style':
            continue
        text = re.sub(r'/\*.*?\*/', '', ''.join(el.itertext()), flags=re.S)
        for selectors, body in re.findall(r'([^{}]+)\{([^{}]*)\}', text):
            for selector in selectors.split(','):
                name = selector.strip()
                if re.fullmatch(r'\.[\w-]+', name):
                    result.setdefault(name[1:], {}).update(declarations(body))
    return result


def _offset(value):
    try:
        value = value.strip()
        return max(0.0, min(1.0, float(value[:-1]) / 100 if value.endswith('%')
                            else float(value)))
    except ValueError as exc:
        raise ChevronError('data.corrupt', 'неверная позиция цвета градиента') from exc


def _stops(node, color):
    """Цветовые точки в порядке SVG с неубывающими позициями."""
    result = []
    for el in node:
        if _tag(el) != 'stop':
            continue
        style = declarations(el.get('style', ''))
        rgb = color(style.get('stop-color', el.get('stop-color', 'black')))
        if rgb is None:
            rgb = (0, 0, 0)
        off = _offset(el.get('offset', '0'))
        result.append((max(result[-1][0], off) if result else off, rgb))
    return result


def _average(stops):
    """Среднее линейно интерполированных цветов по всей длине."""
    if len(stops) == 1:
        return stops[0][1]
    points = [(0.0, stops[0][1]), *stops, (1.0, stops[-1][1])]
    channels = [0.0, 0.0, 0.0]
    for (a, left), (b, right) in zip(points, points[1:]):
        for i in range(3):
            channels[i] += (b - a) * (left[i] + right[i]) / 2
    return tuple(max(0, min(255, int(v + 0.5))) for v in channels)


def gradients(root, color):
    """Собрать средние цвета, разрешая цепочки href и отклоняя циклы."""
    nodes = {el.get('id'): el for el in root.iter()
             if _tag(el) in ('linearGradient', 'radialGradient') and el.get('id')}
    result = {}
    def resolve(key, stack):
        if key in result:
            return result[key]
        if key in stack or key not in nodes:
            raise ChevronError('data.corrupt', f'нет градиента или цикл: {key!r}')
        node = nodes[key]
        stops = _stops(node, color)
        ref = node.get('href') or node.get('{http://www.w3.org/1999/xlink}href')
        if not stops and ref and ref.startswith('#'):
            result[key] = resolve(ref[1:], stack | {key})
        elif stops:
            result[key] = _average(stops)
        else:
            raise ChevronError('data.corrupt', f'нет цветов градиента {key!r}')
        return result[key]
    for key in nodes:
        resolve(key, set())
    return result


def paint(value, colors):
    """Ссылку url(#id) заменить на средний цвет; остальные значения не менять."""
    match = re.fullmatch(r'url\(\s*["\']?#([^\s"\')]+)["\']?\s*\)', value.strip())
    if not match:
        return value
    key = match.group(1)
    if key not in colors:
        raise ChevronError('data.corrupt', f'нет градиента {key!r}')
    return '#%02x%02x%02x' % colors[key]


def run(value):
    """Прозрачная передача данных при проверке цепочки узлов."""
    return bytes(value)
