"""Непрерывная поперечная фаза гладьевых стежков на связных ветвях."""
from collections import deque
import math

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



def _hole(component, width):
    """Найти единственное замкнутое отверстие связной ветви."""
    points = {(i % width, i // width) for i in component}
    xs, ys = zip(*points)
    x0, x1, y0, y1 = min(xs)-1, max(xs)+1, min(ys)-1, max(ys)+1
    visited = set(points)
    def flood(start):
        queue, region = deque([start]), []
        visited.add(start)
        while queue:
            x, y = queue.popleft()
            region.append((x, y))
            for xx, yy in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                if x0 <= xx <= x1 and y0 <= yy <= y1 and (xx, yy) not in visited:
                    visited.add((xx, yy))
                    queue.append((xx, yy))
        return region
    flood((x0, y0))
    holes = []
    for y in range(y0+1, y1):
        for x in range(x0+1, x1):
            if (x, y) not in visited:
                holes.append(flood((x, y)))
                if len(holes) > 1:
                    return None
    if not holes:
        return None
    hole = holes[0]
    return sum(x for x, _ in hole)/len(hole), sum(y for _, y in hole)/len(hole)


def _cycle(component, width, normals, spacing):
    """Периодическая фаза замкнутой ветви с измеренной длиной средней линии."""
    center = _hole(component, width)
    if center is None:
        return None
    cx, cy = center
    bins, count = [0.0]*360, [0]*360
    for i in component:
        x, y = i % width-cx, i // width-cy
        k = int((math.atan2(y, x) % math.tau)*360/math.tau) % 360
        bins[k] += math.hypot(x, y)
        count[k] += 1
    if sum(v > 0 for v in count) < 90:
        return None
    mean = sum(bins)/len(component)
    radii = [bins[k]/count[k] if count[k] else mean for k in range(360)]
    arc = [0.0]
    for k in range(360):
        a, b = radii[k], radii[(k+1) % 360]
        arc.append(arc[-1] + math.hypot(b-a, (a+b)*math.pi/360))
    period = max(1, round(arc[-1]/spacing))*spacing
    seed = component[0]
    nx, ny = normals[seed]
    sign = 1 if nx*(seed % width-cx)+ny*(seed // width-cy) >= 0 else -1
    result = {}
    for i in component:
        angle = (math.atan2(i // width-cy, i % width-cx) % math.tau)*360/math.tau
        k = int(angle) % 360
        value = arc[k] + (arc[k+1]-arc[k])*(angle-k)
        result[i] = sign*value*period/arc[-1]
    return result

def integrate(labels, width, height, normals, spacing=None):
    """Фаза по касательной: отдельно по цветам и несовместимым ветвям."""
    oriented, components = _oriented(normals, labels, width, height)
    graph = _edges(oriented, labels, width, height)
    result = {}
    for component in components:
        loop = _cycle(component, width, oriented, spacing) if spacing else None
        result.update(loop if loop is not None else _solve(graph, component))
    return result


def run(value):
    """Пропуск данных при проверке цепочки."""
    return bytes(value)
