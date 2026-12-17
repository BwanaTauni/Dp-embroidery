"""Непрерывная поперечная фаза гладьевых стежков на связных ветвях."""
from collections import deque

ALIGNMENT = .5


def _neighbors(index, width, height):
    y, x = divmod(index, width)
    for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        xx, yy = x + dx, y + dy
        if 0 <= xx < width and 0 <= yy < height:
            yield yy * width + xx, dx, dy


def _oriented(normals, labels, width, height):
    """Выбрать согласованные знаки нормалей для каждой совместимой ветви."""
    oriented, components = {}, []
    for seed in sorted(normals):
        if seed in oriented:
            continue
        oriented[seed] = normals[seed]
        queue, component = deque([seed]), []
        while queue:
            i = queue.popleft()
            component.append(i)
            a, b = oriented[i]
            for j, _, _ in _neighbors(i, width, height):
                if j in oriented or j not in normals or labels[j] != labels[i]:
                    continue
                c, d = normals[j]
                align = a*c + b*d
                if abs(align) < ALIGNMENT:
                    continue
                sign = 1 if align >= 0 else -1
                oriented[j] = (sign*c, sign*d)
                queue.append(j)
        components.append(component)
    return oriented, components


def _edges(normals, labels, width, height):
    """Составить уравнения разности фазы для совместимых четырёх соседей."""
    graph = {}
    for i, (nx, ny) in normals.items():
        edges = []
        for j, dx, dy in _neighbors(i, width, height):
            if j not in normals or labels[j] != labels[i]:
                continue
            mx, my = normals[j]
            alignment = nx*mx + ny*my
            if alignment < ALIGNMENT:
                continue
            delta = -(ny+my)*.5*dx + (nx+mx)*.5*dy
            edges.append((j, delta, max(.05, alignment ** 4)))
        graph[i] = edges
    return graph


def _solve(graph, component):
    """Начальные значения обходом и 16 детерминированных итераций сглаживания."""
    seed = component[0]
    phase, queue = {seed: 0.0}, deque([seed])
    while queue:
        i = queue.popleft()
        for j, delta, _ in graph[i]:
            if j not in phase:
                phase[j] = phase[i] + delta
                queue.append(j)
    for _ in range(16):
        for i in component[1:]:
            total = weight = 0.0
            for j, delta, w in graph[i]:
                if j in phase:
                    total += w * (phase[j] - delta)
                    weight += w
            if weight:
                phase[i] = total / weight
    return phase


def integrate(labels, width, height, normals):
    """Фаза по касательной: отдельно по цветам и несовместимым ветвям."""
    oriented, components = _oriented(normals, labels, width, height)
    graph = _edges(oriented, labels, width, height)
    result = {}
    for component in components:
        result.update(_solve(graph, component))
    return result


def run(value):
    """Пропуск данных при проверке цепочки."""
    return bytes(value)
