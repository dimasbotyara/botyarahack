"""Небольшой pygame-рендерер официальных SVG-иконок Lucide.

Pygame сам по себе не открывает SVG. Иконки хранятся как официальные
Lucide SVG-файлы, а их stroke-пути аппроксимируются полилиниями и рисуются
pygame. Так не нужны ни Cairo, ни другие дополнительные runtime-пакеты.
"""
from __future__ import annotations

import functools
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pygame

ICON_DIR = Path(__file__).resolve().parent.parent / 'assets' / 'icons' / 'lucide'
_TOKEN_RE = re.compile(r'[AaCcHhLlMmQqSsTtVvZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?')
_ARG_COUNTS = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4,
               'Q': 4, 'T': 2, 'A': 7}


def _flatten_path(path_data: str) -> tuple[tuple[tuple[float, float], ...], ...]:
    """Flatten the path commands used in Lucide SVGs into drawable polylines."""
    tokens = _TOKEN_RE.findall(path_data)
    paths: list[list[tuple[float, float]]] = []
    current_path: list[tuple[float, float]] = []
    x = y = start_x = start_y = 0.0
    last_cubic = last_quad = None
    command = None
    i = 0

    def read_point(px, py, relative):
        if relative:
            return x + px, y + py
        return px, py

    def append_point(point):
        nonlocal x, y
        x, y = point
        if not current_path or point != current_path[-1]:
            current_path.append(point)

    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in 'Zz':
                if current_path:
                    append_point((start_x, start_y))
                    paths.append(current_path)
                    current_path = []
                x, y = start_x, start_y
                last_cubic = last_quad = None
                command = None
                continue
        if command is None:
            continue
        upper = command.upper()
        count = _ARG_COUNTS.get(upper)
        if count is None or i + count > len(tokens) or tokens[i].isalpha():
            command = None
            continue
        vals = [float(v) for v in tokens[i:i + count]]
        i += count
        relative = command.islower()
        old_x, old_y = x, y

        if upper == 'M':
            point = read_point(vals[0], vals[1], relative)
            if current_path:
                paths.append(current_path)
            current_path = []
            start_x, start_y = point
            append_point(point)
            command = 'l' if relative else 'L'
            last_cubic = last_quad = None
        elif upper == 'L':
            append_point(read_point(vals[0], vals[1], relative))
            last_cubic = last_quad = None
        elif upper == 'H':
            append_point((x + vals[0] if relative else vals[0], y))
            last_cubic = last_quad = None
        elif upper == 'V':
            append_point((x, y + vals[0] if relative else vals[0]))
            last_cubic = last_quad = None
        elif upper == 'C':
            c1 = read_point(vals[0], vals[1], relative)
            c2 = read_point(vals[2], vals[3], relative)
            end = read_point(vals[4], vals[5], relative)
            for n in range(1, 13):
                t = n / 12
                u = 1 - t
                append_point((u**3 * old_x + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0],
                              u**3 * old_y + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]))
            last_cubic, last_quad = c2, None
        elif upper == 'S':
            c1 = ((2 * old_x - last_cubic[0], 2 * old_y - last_cubic[1])
                  if last_cubic else (old_x, old_y))
            c2 = read_point(vals[0], vals[1], relative)
            end = read_point(vals[2], vals[3], relative)
            for n in range(1, 13):
                t = n / 12
                u = 1 - t
                append_point((u**3 * old_x + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0],
                              u**3 * old_y + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]))
            last_cubic, last_quad = c2, None
        elif upper == 'Q':
            control = read_point(vals[0], vals[1], relative)
            end = read_point(vals[2], vals[3], relative)
            for n in range(1, 9):
                t = n / 8
                u = 1 - t
                append_point((u*u*old_x + 2*u*t*control[0] + t*t*end[0],
                              u*u*old_y + 2*u*t*control[1] + t*t*end[1]))
            last_quad, last_cubic = control, None
        elif upper == 'T':
            control = ((2 * old_x - last_quad[0], 2 * old_y - last_quad[1])
                       if last_quad else (old_x, old_y))
            end = read_point(vals[0], vals[1], relative)
            for n in range(1, 9):
                t = n / 8
                u = 1 - t
                append_point((u*u*old_x + 2*u*t*control[0] + t*t*end[0],
                              u*u*old_y + 2*u*t*control[1] + t*t*end[1]))
            last_quad, last_cubic = control, None
        elif upper == 'A':
            end = read_point(vals[5], vals[6], relative)
            points = _arc_points((x, y), end, vals[0], vals[1], vals[2],
                                 bool(vals[3]), bool(vals[4]))
            for point in points:
                append_point(point)
            last_cubic = last_quad = None
        if upper not in ('C', 'S', 'Q', 'T'):
            if upper not in ('M',):
                last_cubic = last_quad = None

    if current_path:
        paths.append(current_path)
    return tuple(tuple(path) for path in paths if len(path) > 1)


def _arc_points(start, end, rx, ry, rotation, large_arc, sweep):
    """SVG endpoint-arc conversion; returns sampled points excluding start."""
    x1, y1 = start
    x2, y2 = end
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or start == end:
        return (end,)
    phi = math.radians(rotation % 360)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp = cos_phi * dx + sin_phi * dy
    yp = -sin_phi * dx + cos_phi * dy
    scale = xp*xp/(rx*rx) + yp*yp/(ry*ry)
    if scale > 1:
        factor = math.sqrt(scale)
        rx, ry = rx * factor, ry * factor
    denom = rx*rx*yp*yp + ry*ry*xp*xp
    numer = max(0.0, rx*rx*ry*ry - denom)
    sign = -1 if large_arc == sweep else 1
    coef = sign * math.sqrt(numer / denom) if denom else 0.0
    cxp = coef * rx * yp / ry
    cyp = coef * -ry * xp / rx
    cx = cos_phi * cxp - sin_phi * cyp + (x1 + x2) / 2
    cy = sin_phi * cxp + cos_phi * cyp + (y1 + y2) / 2
    ux, uy = (xp - cxp) / rx, (yp - cyp) / ry
    vx, vy = (-xp - cxp) / rx, (-yp - cyp) / ry
    theta = math.atan2(uy, ux)
    delta = math.atan2(ux*vy - uy*vx, ux*vx + uy*vy)
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    steps = max(3, math.ceil(abs(delta) / (math.pi / 12)))
    points = []
    for n in range(1, steps + 1):
        angle = theta + delta * n / steps
        px = rx * math.cos(angle)
        py = ry * math.sin(angle)
        points.append((cx + cos_phi*px - sin_phi*py,
                       cy + sin_phi*px + cos_phi*py))
    points[-1] = end
    return points


@functools.lru_cache(maxsize=32)
def _elements(name: str):
    root = ET.parse(ICON_DIR / f'{name}.svg').getroot()
    vb = [float(v) for v in root.attrib.get('viewBox', '0 0 24 24').split()]
    shapes = []
    for el in root:
        tag = el.tag.rsplit('}', 1)[-1]
        attrs = el.attrib
        if tag == 'path':
            shapes.extend(('polyline', path) for path in _flatten_path(attrs['d']))
        elif tag in ('line', 'circle', 'rect'):
            keys = {'line': ('x1','y1','x2','y2'), 'circle': ('cx','cy','r'),
                    'rect': ('x','y','width','height')}[tag]
            shapes.append((tag, tuple(float(attrs[k]) for k in keys)))
        elif tag == 'polyline':
            nums = [float(n) for n in re.findall(r'-?\d+(?:\.\d+)?', attrs['points'])]
            shapes.append((tag, tuple(zip(nums[::2], nums[1::2]))) )
    return tuple(vb), tuple(shapes)


def draw_icon(surface: pygame.Surface, name: str, rect: pygame.Rect | tuple,
              color: tuple[int, int, int], width: int = 2) -> None:
    """Нарисовать Lucide SVG с supersampling-сглаживанием."""
    rect = pygame.Rect(rect)
    image = _raster_icon(name, rect.width, rect.height, tuple(color), width)
    surface.blit(image, rect.topleft)


@functools.lru_cache(maxsize=512)
def _raster_icon(name: str, width_px: int, height_px: int,
                 color: tuple[int, int, int], stroke_width: int) -> pygame.Surface:
    """Растеризовать вектор в 4× размере и сгладить до конечного растра."""
    supersample = 4
    out_w, out_h = max(1, width_px), max(1, height_px)
    high_w, high_h = out_w * supersample, out_h * supersample
    (vx, vy, vw, vh), shapes = _elements(name)
    scale = min(high_w / vw, high_h / vh)
    ox = (high_w - vw * scale) / 2 - vx * scale
    oy = (high_h - vh * scale) / 2 - vy * scale
    high = pygame.Surface((high_w, high_h), pygame.SRCALPHA)

    def point(x, y):
        return round(ox + x * scale), round(oy + y * scale)

    line_width = max(1, round(stroke_width * scale))
    for tag, data in shapes:
        if tag == 'line':
            pygame.draw.line(high, color, point(data[0], data[1]),
                             point(data[2], data[3]), line_width)
        elif tag == 'polyline' and len(data) > 1:
            pygame.draw.lines(high, color, data[0] == data[-1],
                              [point(x, y) for x, y in data], line_width)
        elif tag == 'circle':
            cx, cy, radius = data
            pygame.draw.circle(high, color, point(cx, cy),
                               max(1, round(radius * scale)), line_width)
        elif tag == 'rect':
            x, y, w, h = data
            pygame.draw.rect(high, color,
                             pygame.Rect(*point(x, y), round(w * scale), round(h * scale)),
                             line_width)
    return pygame.transform.smoothscale(high, (out_w, out_h))
